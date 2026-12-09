import glob
import os

import pytest

from population import economy, ruleset, tick, trade, world as W
from population.game import Game
from population.store import Store

RULES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rules")


def setup(tmp_path, mode="democracy", edit=None):
    "A started 3-player game; `edit` may change the economy settings (a dict merged over them) before it starts."
    g = Game(Store(str(tmp_path / "e.db")))
    g.open_signup(mode)
    if edit:
        g.rules["economy"] = economy.merge(g.rules["economy"], edit)
        economy.fill(g.rules)
    for i, name in enumerate(["Ada", "Ben", "Cy"]):
        g.join(100 + i, name)
    g.start(6, seed=4)
    return g


def blank(g):
    "No jobs, no income, no tax, no money moving: each test switches on just what it checks."
    g.rules["economy"] = economy.merge(g.rules["economy"], {
        "taxes": {k: {"rate_percent": 0, "brackets": []} for k in economy.TAXES},
        "labor": {"basic_income": 0, "unemployment_benefit": 0}})
    economy.fill(g.rules)
    for n in g.world["nations"]:
        n["output"], n["idle"] = {}, 0
    return g.world, g.rules


def test_tax_math_flat_and_marginal_brackets():
    assert economy.tax_on(50, {"rate_percent": 10, "brackets": []}) == 5
    assert economy.tax_on(-3, {"rate_percent": 10, "brackets": []}) == 0
    bands = {"rate_percent": 0, "brackets": [[0, 10], [10, 30], [30, 50]]}
    assert economy.tax_on(10, bands) == 1                       # 10 at 10%
    assert economy.tax_on(40, bands) == 1 + 6 + 5               # 10 at 10%, 20 at 30%, 10 at 50%


def test_a_mode_without_an_economy_block_is_untouched(tmp_path):
    rules = ruleset.load(os.path.join(RULES, "feudalism.json"))
    assert not economy.on(rules)
    assert economy.priced({}, rules, {"wood": 3}) == {"wood": 3}
    economy.run({}, rules)                                      # does nothing, needs no world


def test_income_tax_goes_to_the_treasury(tmp_path):
    g = setup(tmp_path)
    w, rules = blank(g)
    rules["economy"]["taxes"]["income"]["rate_percent"] = 25
    a = w["nations"][0]
    a["output"], a["resources"]["coin"] = {"coin": 20}, 100
    economy.run(w, rules)
    assert a["resources"]["coin"] == 95 and w["treasury"]["coin"] == 5
    assert w["econ_last"]["taxes"]["income"] == 5


def test_a_tax_takes_only_what_the_citizen_has(tmp_path):
    g = setup(tmp_path)
    w, rules = blank(g)
    rules["economy"]["taxes"]["wealth"]["rate_percent"] = 100
    a = w["nations"][0]
    for n in w["nations"]:
        n["resources"]["coin"] = 0
    a["resources"]["coin"] = 7
    economy.run(w, rules)
    assert a["resources"]["coin"] == 0 and w["treasury"]["coin"] == 7


def test_property_tax_counts_tiles_at_the_land_value(tmp_path):
    g = setup(tmp_path)
    w, rules = blank(g)
    rules["economy"]["land"]["value"] = 10
    rules["economy"]["taxes"]["property"]["rate_percent"] = 10      # 1 coin a tile
    a = w["nations"][0]
    a["resources"]["coin"] = 100
    economy.run(w, rules)
    assert a["resources"]["coin"] == 100 - len(W.owned(w, 0))


def test_ownership_shares_split_what_is_made(tmp_path):
    g = setup(tmp_path)
    w, rules = blank(g)
    rules["economy"]["ownership"]["default"] = {"owner": 40, "treasury": 30, "commons": 30}
    a, b, c = w["nations"]
    for n in (a, b, c):
        n["resources"]["food"] = 0
    a["output"], a["resources"]["food"] = {"food": 100}, 100
    economy.run(w, rules)
    assert w["treasury"]["food"] == 30 and b["resources"]["food"] == 10 and c["resources"]["food"] == 10
    assert a["resources"]["food"] == 50                           # 40 owner + its own 10 of the commons
    assert sum(n["resources"]["food"] for n in (a, b, c)) + w["treasury"]["food"] == 100


def test_a_resource_can_have_its_own_shares(tmp_path):
    g = setup(tmp_path)
    w, rules = blank(g)
    rules["economy"]["ownership"]["resources"] = {"stone": {"owner": 0, "treasury": 100, "commons": 0}}
    a = w["nations"][0]
    a["output"] = {"stone": 10, "wood": 10}
    a["resources"]["stone"] = a["resources"]["wood"] = 10
    economy.run(w, rules)
    assert a["resources"]["stone"] == 0 and a["resources"]["wood"] == 10 and w["treasury"]["stone"] == 10


def test_benefits_are_paid_from_the_treasury_and_shared_out_when_it_runs_short(tmp_path):
    g = setup(tmp_path)
    w, rules = blank(g)
    rules["economy"]["labor"]["basic_income"] = 10
    for n in w["nations"]:
        n["resources"]["coin"] = 0
    w["treasury"]["coin"] = 15                                    # owed 30, has 15: everyone gets half
    economy.run(w, rules)
    assert [n["resources"]["coin"] for n in w["nations"]] == [5, 5, 5] and w["treasury"]["coin"] == 0


def test_unemployment_benefit_counts_idle_workers_and_a_mint_creates_money(tmp_path):
    g = setup(tmp_path)
    w, rules = blank(g)
    rules["economy"]["labor"].update({"unemployment_benefit": 2, "funded_by": "mint"})
    a = w["nations"][0]
    a["idle"], a["resources"]["coin"] = 4, 0
    economy.run(w, rules)
    assert a["resources"]["coin"] == 8 and w["treasury"].get("coin", 0) == 0


def test_benefits_can_be_paid_in_goods(tmp_path):
    g = setup(tmp_path)
    w, rules = blank(g)
    rules["economy"]["labor"].update({"basic_income": 3, "paid_in": "food", "funded_by": "mint"})
    a = w["nations"][0]
    a["resources"]["food"] = 0
    economy.run(w, rules)
    assert a["resources"]["food"] == 3


def test_loans_from_the_treasury_with_interest_and_repayment(tmp_path):
    g = setup(tmp_path, edit={"banks": {"enabled": True, "lender": "treasury", "interest_percent": 10,
                                        "max_loan": 100, "repay_percent": 0}})
    w, rules = blank(g)
    a = w["nations"][0]
    a["resources"]["coin"] = 0
    with pytest.raises(ValueError):
        economy.borrow(w, rules, 0, 50)                           # the treasury is empty
    w["treasury"]["coin"] = 80
    economy.borrow(w, rules, 0, 50)
    assert a["resources"]["coin"] == 50 and w["treasury"]["coin"] == 30 and economy.debt(w, 0) == 50
    with pytest.raises(ValueError):
        economy.borrow(w, rules, 0, 60)                           # over the limit
    economy.run(w, rules)
    assert economy.debt(w, 0) == 55                               # 10% interest
    a["resources"]["coin"] = 100
    economy.repay(w, rules, 0, 100)                               # pays what it owes, no more
    assert economy.debt(w, 0) == 0 and a["resources"]["coin"] == 45 and w["treasury"]["coin"] == 30 + 55


def test_automatic_repayment_each_night(tmp_path):
    g = setup(tmp_path, edit={"banks": {"enabled": True, "lender": "bank", "interest_percent": 0,
                                        "max_loan": 100, "repay_percent": 50}})
    w, rules = blank(g)
    w["nations"][0]["resources"]["coin"] = 0
    economy.borrow(w, rules, 0, 40)
    economy.run(w, rules)
    assert economy.debt(w, 0) == 20 and w["nations"][0]["resources"]["coin"] == 20


def test_no_loans_when_banks_are_off(tmp_path):
    g = setup(tmp_path, edit={"banks": {"enabled": False}})
    with pytest.raises(ValueError):
        economy.borrow(g.world, g.rules, 0, 10)


def test_inflation_raises_land_and_building_prices(tmp_path):
    g = setup(tmp_path, edit={"money": {"inflation_percent": 10}})
    w, rules = blank(g)
    before = tick.claim_cost(w, rules, 0)["coin"]
    economy.run(w, rules)
    economy.run(w, rules)
    assert w["price_level"] == 121 and tick.claim_cost(w, rules, 0)["coin"] > before


def test_coins_lose_value_when_they_decay(tmp_path):
    g = setup(tmp_path, edit={"money": {"coin_decay_percent": 10}})
    w, rules = blank(g)
    w["nations"][0]["resources"]["coin"] = 100
    economy.run(w, rules)
    assert w["nations"][0]["resources"]["coin"] == 90


def test_free_land_and_closed_land(tmp_path):
    g = setup(tmp_path, edit={"land": {"claims": "free"}})
    assert tick.claim_cost(g.world, g.rules, 0) == {}
    g = setup(tmp_path / "x" if (tmp_path / "x").mkdir() is None else tmp_path, edit={"land": {"claims": "closed"}})
    w = g.world
    free = next(k for k in w["tiles"] if W.is_free_land(w, k) and any(w["tiles"][x]["owner"] == 0 for x in tick.neighbors(k) if x in w["tiles"]))
    n = w["nations"][0]
    tick.do_claim(w, g.rules, n, {"tile": free})
    assert w["tiles"][free]["owner"] is None and "closed" in w["events"]["0"][-1]


def test_barter_economy_has_no_coin_trades(tmp_path):
    g = setup(tmp_path, mode="democracy-barter")
    assert economy.currency(g.rules) is None
    for n in g.world["nations"]:
        assert "coin" not in tick.candidates(g.world, g.rules, W.owned(g.world, n["id"])[0])
    with pytest.raises(ValueError):
        economy.check_offer(g.rules, {"resources": {"coin": 5}}, {"resources": {"food": 5}})
    economy.check_offer(g.rules, {"resources": {"wood": 5}}, {"resources": {"food": 5}})   # goods for goods is fine
    assert tick.claim_cost(g.world, g.rules, 0).get("wood", 0) > 0                          # land is bought with goods


def test_barter_taxes_are_paid_in_goods(tmp_path):
    g = setup(tmp_path, mode="democracy-barter")
    w, rules = g.world, g.rules
    a = w["nations"][0]
    a["output"], a["resources"]["food"] = {"food": 50}, 100
    economy.run(w, rules)
    assert w["treasury"]["food"] == 5 and a["resources"]["food"] == 95


def test_price_control_caps_coins_per_unit(tmp_path):
    g = setup(tmp_path, edit={"money": {"max_price_per_unit": 3}})
    economy.check_offer(g.rules, {"resources": {"food": 10}}, {"resources": {"coin": 30}})
    with pytest.raises(ValueError, match="price control"):
        economy.check_offer(g.rules, {"resources": {"food": 10}}, {"resources": {"coin": 31}})


def test_sales_tax_is_taken_from_what_the_buyer_pays(tmp_path):
    g = setup(tmp_path, edit={"taxes": {"sales": {"rate_percent": 10}}})
    w, rules = g.world, g.rules
    w["treasury"]["coin"] = 0
    got = economy.sales_cut(w, rules, {"coin": 50, "food": 5})
    assert got == {"coin": 45, "food": 5} and w["treasury"]["coin"] == 5
    economy.run(w, rules)
    assert w["econ_last"]["taxes"]["sales"] == 5


def test_a_preset_lists_only_what_differs(tmp_path):
    base = ruleset.load(os.path.join(RULES, "democracy.json"))
    soc = ruleset.load(os.path.join(RULES, "democracy-socialist.json"))
    assert soc["peace"] and soc["resources"] == base["resources"] and "extends" not in soc
    assert soc["economy"]["land"]["claims"] == "free" and base["economy"]["land"]["claims"] == "price"
    assert soc["economy"]["taxes"]["wealth"]["brackets"] == [[60, 10]]


@pytest.mark.parametrize("edit,message", [
    ({"money": {"currency": "gold"}}, "currency"),
    ({"land": {"claims": "sometimes"}}, "claims"),
    ({"ownership": {"default": {"owner": 50, "treasury": 10, "commons": 10}}}, "adding to 100"),
    ({"taxes": {"income": {"rate_percent": 150}}}, "0 to 100"),
    ({"taxes": {"income": {"brackets": [[10, 5], [0, 5]]}}}, "go up"),
    ({"taxes": {"income": {"in": "gold"}}}, "unknown resource"),
    ({"labor": {"funded_by": "magic"}}, "funded_by"),
])
def test_bad_settings_are_refused(edit, message):
    rules = ruleset.load(os.path.join(RULES, "democracy.json"))
    rules["economy"] = economy.merge(rules["economy"], edit)
    with pytest.raises(ValueError, match=message):
        ruleset.check(rules)


def test_every_preset_loads_starts_and_runs_nights(tmp_path):
    for i, path in enumerate(sorted(glob.glob(os.path.join(RULES, "democracy*.json")))):
        mode = os.path.basename(path)[:-5]
        sub = tmp_path / str(i)
        sub.mkdir()
        g = setup(sub, mode=mode)
        for _ in range(8):
            g.run_tick()
        assert g.world["winner"] is None
        assert all(n["resources"][r] >= 0 for n in g.world["nations"] for r in n["resources"]), mode


def test_stats_describe_the_country(tmp_path):
    g = setup(tmp_path)
    w, rules = blank(g)
    for n, coins in zip(w["nations"], (0, 0, 90)):
        n["resources"]["coin"] = coins
        n["idle"] = 1
    s = economy.stats(w, rules)
    assert s["citizens"] == 3 and s["money_held"] == 90 and s["inequality"] > 0
    assert s["richest"][0][1] == "Cy" and 0 < s["unemployment_percent"] <= 100
    assert economy.gini([5, 5, 5]) == 0 and economy.gini([0, 0, 10]) > 50


def test_economy_rules_appear_only_in_modes_with_an_economy(tmp_path):
    from population import rulepanel
    mixed = setup(tmp_path)
    assert "eco_income_tax" in rulepanel.keys(mixed.rules, "economy")
    plain = ruleset.load(os.path.join(RULES, "feudalism.json"))
    assert rulepanel.keys(plain, "economy") == []


def test_admin_changes_economy_rules_at_the_next_night(tmp_path):
    g = setup(tmp_path)
    g.queue_rule("eco_income_tax", 40)
    assert g.rules["economy"]["taxes"]["income"]["rate_percent"] == 10           # not yet
    g.run_tick()
    assert g.rules["economy"]["taxes"]["income"]["rate_percent"] == 40


def test_state_and_shared_shares_always_leave_the_owner_the_rest(tmp_path):
    from population import rulepanel
    g = setup(tmp_path)
    rulepanel.apply(g.world, g.rules, "eco_state_share", 30)
    rulepanel.apply(g.world, g.rules, "eco_commons_share", 20)
    assert g.rules["economy"]["ownership"]["default"] == {"owner": 50, "treasury": 30, "commons": 20}
    with pytest.raises(ValueError, match="more than 100"):
        rulepanel.check(g.rules, "eco_state_share", 90)
    economy.validate(g.rules)


def test_help_has_an_economy_page_that_matches_the_settings(tmp_path):
    from population import guide
    for mode, words in (("democracy", ["Income tax: 10%", "Loans"]), ("democracy-barter", ["none - trade goods for goods", "paid in food"]),
                        ("democracy-socialist", ["Land is free", "Basic income", "brackets"])):
        rules = ruleset.load(os.path.join(RULES, mode + ".json"))
        page = guide.help_page(rules, "economy")
        assert len(page) < 1800 and all(w in page for w in words), (mode, page)
        assert "economy" in guide.help_tabs(rules)
        assert "/country" in guide.help_page(rules, "commands")
    assert "economy" not in guide.help_tabs(ruleset.load(os.path.join(RULES, "feudalism.json")))


def test_game_commands_borrow_repay_country_richest_and_treasury_pay(tmp_path):
    g = setup(tmp_path, edit={"banks": {"enabled": True, "lender": "bank", "interest_percent": 0, "max_loan": 100, "repay_percent": 0}})
    from population.game import GameError
    g.borrow(100, 30)
    assert "owe 25" in g.repay(100, 5) and "Ada" in g.richest() and "Treasury" in g.country()
    g.world["treasury"]["coin"] = 10
    assert "Paid 4" in g.treasury_pay(101, "coin", 4) and g.world["treasury"]["coin"] == 6
    with pytest.raises(GameError):
        g.treasury_pay(101, "coin", 50)
    assert "no winner" in g.end() and g.phase == "over" and g.world["winner"] is None


def test_modes_without_an_economy_say_so(tmp_path):
    from population.game import GameError
    with pytest.raises(GameError):
        setup(tmp_path, mode="feudalism").country()


def test_activity_shows_the_country_only_where_there_is_an_economy(tmp_path):
    from activity import server
    mixed = setup(tmp_path)
    data = server.nation_data(mixed, 100, 0)
    assert data["peace"] and data["economy"]["loans"] and "Treasury" in data["economy"]["country"]
    sub = tmp_path / "f"
    sub.mkdir()
    feud = setup(sub, mode="feudalism")
    data = server.nation_data(feud, 100, 0)
    assert data["economy"] is None and not data["peace"]


def test_claim_prices_can_be_paid_into_the_treasury(tmp_path):
    g = setup(tmp_path)                                           # the Mixed preset pays land into the treasury
    w, rules = blank(g)
    w["treasury"]["coin"] = 0
    w["nations"][0]["resources"]["coin"] = 500
    free = next(k for k in w["tiles"] if W.is_free_land(w, k) and any(w["tiles"][x]["owner"] == 0 for x in tick.neighbors(k) if x in w["tiles"]))
    cost = tick.claim_cost(w, rules, 0)
    tick.do_claim(w, rules, w["nations"][0], {"tile": free})
    assert w["tiles"][free]["owner"] == 0 and w["treasury"]["coin"] == cost["coin"] > 0
    rules["economy"]["land"]["proceeds"] = "nowhere"
    w["treasury"]["coin"] = 0
    w["nations"][0]["claims_this_tick"] = 0
    free2 = next(k for k in w["tiles"] if W.is_free_land(w, k) and any(w["tiles"][x]["owner"] == 0 for x in tick.neighbors(k) if x in w["tiles"]))
    tick.do_claim(w, rules, w["nations"][0], {"tile": free2})
    assert w["treasury"]["coin"] == 0


def test_new_land_from_expanding_is_partly_public_too(tmp_path):
    g = setup(tmp_path)
    old = set(g.world["tiles"])
    g.expand(2)
    new = [t for k, t in g.world["tiles"].items() if k not in old and t["terrain"] != "water"]
    share = sum(1 for t in new if t.get("public")) / len(new)
    assert 0.05 <= share <= 0.15                                   # the ruleset says 10%
    feud = setup(tmp_path / "f" if (tmp_path / "f").mkdir() is None else tmp_path, mode="feudalism")
    feud.expand(1)
    assert not any(t.get("public") for t in feud.world["tiles"].values())


# ---------- the founder's setup wizard ----------

def opened(tmp_path, mode="democracy", players=3):
    g = Game(Store(str(tmp_path / "w.db")))
    g.open_signup(mode)
    for i in range(players):
        g.join(100 + i, "P%d" % i)
    return g


def test_start_setup_closes_signups_and_waits_for_the_founder(tmp_path):
    from population.game import GameError
    g = opened(tmp_path)
    assert g.has_setup()
    g.start_setup(101, channel=55, expected_players=8)
    assert g.phase == "setup" and g.signups_closed and g.world is None
    with pytest.raises(GameError):
        g.join(999, "Late")
    assert not g.has_setup()                                       # already in setup
    with pytest.raises(GameError, match="Only the founder"):
        g.wizard_state(100)                                        # somebody else
    assert g.wizard_state(101)["preset"] == "democracy"


def test_modes_without_an_economy_have_no_setup(tmp_path):
    g = opened(tmp_path, mode="feudalism")
    assert not g.has_setup()


def test_nobody_joined_means_no_setup(tmp_path):
    from population.game import GameError
    g = opened(tmp_path, players=0)
    with pytest.raises(GameError, match="Nobody"):
        g.start_setup(1)


def test_the_founder_sets_things_and_bad_values_change_nothing(tmp_path):
    from population.game import GameError
    g = opened(tmp_path)
    g.start_setup(101)
    g.wizard_set(101, "income_tax", 35)
    g.wizard_set(101, "country_name", "Elbonia")
    assert g.draft()[0]["economy"]["taxes"]["income"]["rate_percent"] == 35
    for key, bad in (("income_tax", 500), ("claims", "sometimes"), ("country_name", "x"), ("nonsense", 1), ("inflation", True)):
        with pytest.raises(GameError):
            g.wizard_set(101, key, bad)
    assert g.setup["set"] == {"income_tax": 35, "country_name": "Elbonia"}
    g.wizard_set(101, "state_share", 60)
    with pytest.raises(GameError, match="more than 100"):
        g.wizard_set(101, "commons_share", 50)
    assert "commons_share" not in g.setup["set"]


def test_a_flat_rate_replaces_the_presets_brackets(tmp_path):
    g = opened(tmp_path, mode="democracy-socialist")
    g.start_setup(101)
    assert g.wizard_state(101)["brackets"]["income_tax"] is True
    g.wizard_set(101, "income_tax", 20)
    assert g.draft()[0]["economy"]["taxes"]["income"]["brackets"] == [] and g.wizard_state(101)["brackets"]["income_tax"] is False


def test_changing_the_preset_resets_choices_but_keeps_name_and_size(tmp_path):
    g = opened(tmp_path)
    g.start_setup(101)
    g.wizard_set(101, "income_tax", 35)
    g.wizard_set(101, "country_name", "Elbonia")
    g.wizard_set(101, "radius", 6)
    g.wizard_preset(101, "democracy-barter")
    assert g.setup["set"] == {"country_name": "Elbonia", "radius": 6}
    assert g.wizard_state(101)["preset"] == "democracy-barter"
    assert g.draft()[0]["economy"]["money"]["enabled"] is False


def test_finishing_builds_the_world_with_the_chosen_economy(tmp_path):
    g = opened(tmp_path)
    g.start_setup(101, channel=77)
    g.wizard_preset(101, "democracy-capitalist")
    g.wizard_set(101, "country_name", "Elbonia")
    g.wizard_set(101, "radius", 5)
    g.wizard_set(101, "inflation", 7)
    assert "begun" in g.finish_setup(101)
    assert g.phase == "running" and g.setup is None and g.world["radius"] == 5
    assert g.rules["country"]["name"] == "Elbonia" and g.rules["economy"]["money"]["inflation_percent"] == 7
    assert g.rules["name"] == "Democracy (Capitalist)" and g.store.get("report_channel") == 77
    assert g.players and g.world["treasury"] == {"coin": 0}


def test_only_the_founder_can_finish_but_the_system_can_with_defaults(tmp_path):
    from population.game import GameError
    g = opened(tmp_path)
    g.start_setup(101)
    with pytest.raises(GameError):
        g.finish_setup(100)
    assert g.phase == "setup"
    g.finish_setup()                                              # an admin or the time-out
    assert g.phase == "running" and g.rules["name"] == "Democracy (Mixed)"


def test_the_setup_times_out_after_48_hours(tmp_path):
    g = opened(tmp_path)
    g.start_setup(101, now=1000.0)
    assert g.setup["deadline"] == 1000.0 + 48 * 3600
    assert not g.setup_overdue(1000.0 + 48 * 3600 - 1) and g.setup_overdue(1000.0 + 48 * 3600)
    assert not opened(tmp_path / "x" if (tmp_path / "x").mkdir() is None else tmp_path).setup_overdue()   # no setup, never overdue


def test_setup_survives_a_restart(tmp_path):
    g = opened(tmp_path)
    g.start_setup(101)
    g.wizard_set(101, "income_tax", 35)
    again = Game(Store(str(tmp_path / "w.db")))
    assert again.phase == "setup" and again.setup["set"] == {"income_tax": 35} and again.wizard_state(101)["fields"]


def test_a_failed_finish_leaves_the_setup_in_place(tmp_path):
    from population.game import GameError
    g = opened(tmp_path)
    g.start_setup(101)
    g.signups = []                                                # nobody left, so the world cannot be built
    with pytest.raises(GameError):
        g.finish_setup(101)
    assert g.phase == "setup" and g.signups_closed and g.rules["name"] == "Democracy (Mixed)"


# ---------- citizens enrolled by role ----------

def test_enroll_signs_citizens_up_under_their_own_name(tmp_path):
    g = opened(tmp_path, players=0)
    assert g.enroll(7, "Rory the Great") is True and g.signups == [{"uid": "7", "name": "Rory the Great"}]
    assert g.enroll(7, "Rory the Great") is False                    # already in
    assert g.enroll(8, "Rory the Great") is True and g.signups[1]["name"] == "Rory the Great 2"      # same name: a number
    assert g.enroll(9, "x")  and g.signups[2]["name"] == "x_"                                          # too short
    assert g.enroll(10, "A" * 40) and len(g.signups[3]["name"]) == 20                                  # too long
    assert g.enroll(11, "   ") and g.signups[4]["name"] == "Citizen"


def test_enroll_also_works_during_setup_and_in_a_running_game(tmp_path):
    g = opened(tmp_path, players=1)
    g.start_setup(100)
    assert g.enroll(50, "Late") and any(s["uid"] == "50" for s in g.signups)
    g.finish_setup()
    assert "50" in g.players
    assert g.enroll(51, "Later") and "51" in g.players and g.world["nations"][g.players["51"]]["name"] == "Later"
    assert not g.enroll(51, "Later")


def test_enroll_does_nothing_in_other_modes_or_before_a_game(tmp_path):
    assert opened(tmp_path, mode="feudalism").enroll(7, "Rory") is False
    assert Game(Store(str(tmp_path / "none.db"))).enroll(7, "Rory") is False
    g = opened(tmp_path / "o" if (tmp_path / "o").mkdir() is None else tmp_path)
    g.start_setup(100)
    g.finish_setup()
    g.end()
    assert g.enroll(60, "Afterwards") is False                        # the game is over
