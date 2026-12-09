import pytest

from population import tick, world as W
from population.game import Game, GameError, parse_pairs
from population.store import Store


@pytest.fixture
def game(tmp_path):
    g = Game(Store(str(tmp_path / "g.db")))
    g.open_signup("feudalism")
    for i, name in enumerate(["Aldmere", "Brask", "Corvain", "Dunmore"]):
        g.join(100 + i, name)
    g.start(6, seed=5)
    return g


def test_parse_pairs():
    assert parse_pairs("food 5, wood 3") == {"food": 5, "wood": 3}
    with pytest.raises(GameError):
        parse_pairs("food")
    with pytest.raises(GameError):
        parse_pairs("food x")


def test_signup_rules(tmp_path):
    g = Game(Store(str(tmp_path / "g.db")))
    with pytest.raises(GameError):
        g.join(1, "Early")
    g.open_signup("population")
    g.join(1, "Alpha")
    with pytest.raises(GameError):
        g.join(1, "Again")
    with pytest.raises(GameError):
        g.join(2, "alpha")
    with pytest.raises(GameError):
        g.open_signup("nonsense")


def test_status_and_orders(game):
    text = game.status(100)
    assert "Aldmere" in text and "Land: %d" % len(W.owned(game.world, 0)) in text
    assert "knights" in text
    game.priorities(100, "food 5, wood 1")
    assert "wood 1" in game.status(100)
    with pytest.raises(GameError):
        game.status(999)


def test_tick_snapshots_and_rollback(game):
    from population import advice
    game.claim(100, sorted(advice.free_frontier(game.world, 0))[0])
    report = game.run_tick()
    assert "Tick 1" in report and game.world["tick"] == 1
    game.rollback(0)
    assert game.world["tick"] == 0
    with pytest.raises(GameError):
        game.rollback(99)


def test_state_survives_restart(game, tmp_path):
    game.run_tick()
    again = Game(Store(str(tmp_path / "g.db")))
    assert again.phase == "running" and again.world["tick"] == 1 and again.players == game.players


def test_titles_only_in_feudalism(game, tmp_path):
    assert set(game.titles().values()) <= {"Lord", "Baron"} and len(game.titles()) == 4
    g = Game(Store(str(tmp_path / "p.db")))
    g.open_signup("population")
    g.join(1, "Alpha")
    g.join(2, "Beta")
    g.start(5, seed=1)
    assert g.titles() == {}


def test_trade_needs_market(game):
    with pytest.raises(GameError):
        game.trade_offer(100, "Brask", "wood 5", "stone 5")


def apply_now(game, key, value):
    """Queue a rule change and run the tick that puts it in force."""
    game.queue_rule(key, value)
    return game.run_tick()


def test_admin_actions(game):
    apply_now(game, "fog", True)
    assert "Standings are hidden" in game.standings()
    apply_now(game, "fog", False)
    assert "Aldmere" in game.standings()
    assert "radius 7" in game.expand(1)
    assert "joined" in game.add_player(555, "Latecomer")
    assert game.nid(555) == 4
    game.end()
    assert game.phase == "over"


def test_rule_change_waits_for_the_tick_and_is_announced(game):
    assert "next tick" in game.queue_rule("scarcity", 400)
    assert game.rules["claim"]["scarcity_percent"] != 400           # nothing yet
    row = next(r for r in game.rule_rows() if r["key"] == "scarcity")
    assert row["next"] == 400 and row["now"] != 400
    report = game.run_tick()
    assert "Rule change: Land price rise (%)" in report and game.rules["claim"]["scarcity_percent"] == 400
    assert game.pending_rules == {}


def test_rule_limits_and_cancel(game):
    with pytest.raises(GameError):
        game.queue_rule("win_share", 1)
    with pytest.raises(GameError):
        game.queue_rule("nonsense", 1)
    game.queue_rule("expiry", 7)
    assert "stays" in game.queue_rule("expiry", game.rules["trade"]["offer_expires_ticks"])
    assert game.pending_rules == {}


def test_hidden_oil_and_market_rules(game):
    apply_now(game, "hidden_oil", True)
    assert game.world["settings"]["hidden_oil"] is True
    apply_now(game, "hidden_oil", False)
    assert game.world["settings"]["hidden_oil"] is False
    apply_now(game, "market", False)
    assert game.rules["trade"]["requires_market"] is False


def test_rules_survive_rollback_and_restart(game, tmp_path):
    apply_now(game, "fog", True)
    apply_now(game, "workers", 6)
    game.rollback(0)                                         # the world goes back, the rules stay
    assert game.world["settings"]["fog"] is True and game.rules["workers_per_tile"] == 6
    game.queue_rule("expiry", 5)
    again = Game(Store(str(tmp_path / "g.db")))
    assert again.rules["workers_per_tile"] == 6 and again.pending_rules == {"expiry": 5}


def test_info_pages(game):
    from population import infopage
    for tab in infopage.TABS:
        text = infopage.as_text(game.info_page(100, tab))
        assert "Aldmere" in text
    overview = infopage.as_text(game.info_page(100, "overview"))
    for part in ("People", "Work", "Stock", "Land"):
        assert part in overview
    game.priorities(100, "food 5, wood 0, stone 0, ore 0, oil 0, livestock 0")
    work = dict((n, v) for n, v, _ in game.info_page(100, "overview")["fields"])["Work"]
    assert "food" in work and "wood" not in work          # nobody works on wood now


def test_priority_buttons_logic(game):
    assert "now 2" in game.set_priority(100, "food", 2)
    assert game.world["nations"][0]["priorities"]["food"] == 2
    with pytest.raises(GameError):
        game.set_priority(100, "food", 9)
    with pytest.raises(GameError):
        game.set_priority(100, "gold", 1)


def test_info_matches_what_the_tick_produces(game):
    from population import tick
    n = game.world["nations"][0]
    plan = tick.work_plan(game.world, game.rules, n)
    before = dict(n["resources"])
    tick.produce(game.world, game.rules, n)
    for res, (_, amount) in plan.items():
        assert n["resources"][res] == before[res] + amount


def test_orders_are_checked_with_helpful_messages(game):
    from population import advice
    w = game.world
    free = sorted(advice.free_frontier(w, 0))[0]
    far = next(k for k, t in w["tiles"].items() if t["owner"] is None and k not in advice.free_frontier(w, 0)
               and t["terrain"] != "water")
    with pytest.raises(GameError, match="isn't on the map"):
        game.claim(100, "99,99")
    with pytest.raises(GameError, match="doesn't touch your land"):
        game.claim(100, far)
    with pytest.raises(GameError, match="already yours"):
        game.claim(100, w["nations"][0]["capital"])
    assert "queued" in game.claim(100, free)
    other = sorted(advice.free_frontier(w, 0) - {free})[0]
    with pytest.raises(GameError, match="already have a claim queued"):
        game.claim(100, other)
    assert "Cleared 1" in game.cancel(100)
    assert "no queued" in game.cancel(100)
    with pytest.raises(GameError, match="isn't yours"):
        game.build(100, far, "home")
    with pytest.raises(GameError, match="Unknown building"):
        game.build(100, free, "castle")
    with pytest.raises(GameError, match="You have no army"):
        game.move(100, 99, free)
    with pytest.raises(GameError, match="isn't on the map"):
        game.move(100, 1, "99,99")


def test_second_order_counts_what_the_first_costs(game):
    from population import advice
    w = game.world
    mine = next(k for k in w["tiles"] if w["tiles"][k]["owner"] == 0 and w["tiles"][k]["building"] is None)
    w["nations"][0]["resources"].update(wood=12, stone=6)
    game.build(100, mine, "home")                          # costs 10 wood, 5 stone
    other = next(k for k in w["tiles"] if w["tiles"][k]["owner"] == 0 and w["tiles"][k]["building"] is None and k != mine)
    with pytest.raises(GameError, match="Not enough"):
        game.build(100, other, "home")


def test_training_limits_are_explained(game):
    game.world["nations"][0]["resources"]["ore"] = 0
    with pytest.raises(GameError, match="short of"):
        game.train(100, 3)
    game.world["nations"][0]["resources"]["ore"] = 50
    assert "queued" in game.train(100, 2)


def test_advice_names_real_problems(game):
    from population import advice
    w = game.world
    w["nations"][0]["resources"]["food"] = 0
    w["nations"][0]["priorities"]["food"] = 0
    text = " ".join(advice.advice(w, game.rules, 0, limit=10))
    assert "Food runs out" in text
    w["nations"][0]["workers"] = W.housing(w, game.rules, 0)[0]
    assert "Homes are full" in " ".join(advice.advice(w, game.rules, 0, limit=10))


def test_report_and_history_after_a_night(game):
    from population import advice
    assert "No night has passed" in game.report(100)
    game.run_tick()
    game.run_tick()
    text = game.report(100)
    assert "night 2" in text and "Stock:" in text
    rows = advice.history(game.world, 0)
    assert [r["t"] for r in rows] == [1, 2]
    assert len(advice.sparkline([1, 2, 3, 2])) == 4


def test_race_line_and_public_events(game):
    standings = game.standings()
    assert "To win:" in standings and "Leader" in standings
    game.run_tick()
    assert isinstance(game.public_events(), list)
    quiet = game.run_tick(split_log=True)
    assert "Tick 2" in quiet and "To win" in quiet


def test_help_pages_and_welcome(game):
    from population import guide
    for tab in guide.HELP_TABS:
        text = game.help(tab)
        assert 0 < len(text) < 1800                        # fits in one Discord message
    assert "peasant" in game.help("basics") and "Emperor" in game.help("winning")
    assert "Aldmere" in game.welcome("Aldmere")
    msgs = game.start_messages()
    assert set(msgs) == {"100", "101", "102", "103"} and "/zoom" in msgs["100"]


def test_tutorial_walks_through_the_basics():
    from population import advice
    from population.tutorial import Tutorial
    t = Tutorial(555, seed=1)
    g = t.game
    assert "Step 1" in t.hint()
    g.claim(555, sorted(advice.free_frontier(g.world, 0))[0])
    assert "Orders queued" in t.hint()
    t.night()
    assert "Step 2" in t.hint()
    mine = next(k for k in t.land() if g.world["tiles"][k]["building"] is None)
    g.world["nations"][0]["resources"].update(wood=50, stone=50)
    g.build(555, mine, "home")
    t.night()
    assert "Step 3" in t.hint()
    g.set_priority(555, "wood", 4)
    assert "Step 4" in t.hint()
    t.night()
    t.night()
    last = t.hint()
    assert "Step 5" in last and "Activity" in last
    assert "Tutorial complete" in t.hint()
    assert g.world["tick"] == 4 and t.game.world["nations"][1]["alive"]


def test_pacts_are_records_only(game):
    msg = game.pact_propose(100, "Brask", "no attacks until night 30")
    assert "nothing enforces" in msg
    with pytest.raises(GameError):
        game.pact_accept(102, 1)                      # not for Corvain
    game.pact_accept(101, 1)
    assert "Pact 1 with Brask" in game.status(100) and "Pact 1 with Aldmere" in game.status(101)
    assert "Pact 1" in game.pact_list(100)
    game.pact_break(100, 1)                           # allowed, and it is recorded
    assert game.world["pacts"][0]["status"] == "broken" and game.world["pacts"][0]["broken_by"] == 0
    with pytest.raises(GameError):
        game.pact_break(100, 1)
    game.run_tick()
    assert any("broken" in e and "Aldmere" in e for e in game.public_events())
    assert game.pact_list(100) == "You have no pacts. Propose one with /pact propose."


def test_pact_input_checks(game):
    for bad in ("", "x" * 200):
        with pytest.raises(GameError):
            game.pact_propose(100, "Brask", bad)
    with pytest.raises(GameError):
        game.pact_propose(100, "Aldmere", "self pact")
    with pytest.raises(GameError):
        game.pact_propose(100, "Nobody", "hello")
    game.pact_propose(100, "Brask", "peace")
    game.pact_decline(100, 1)
    assert game.world["pacts"][0]["status"] == "withdrawn"


def test_open_offer_status_and_line(game):
    for nid in (0, 1):
        t = next(k for k, v in game.world["tiles"].items() if v["owner"] == nid and v["building"] is None)
        game.world["tiles"][t]["building"] = "market"
    tid, text = game.make_offer(100, "", "wood 5", "stone 2")
    assert "anyone with a Market" in text and "anyone with a Market" in game.offer_line(trade_find(game, tid))
    assert "Offer %d from Aldmere" % tid in game.status(101)
    with pytest.raises(GameError):
        game.trade_decline(101, tid)                  # only the sender can withdraw an open offer
    game.trade_decline(100, tid)
    assert "Offer %d from" % tid not in game.status(101)
    with pytest.raises(GameError):
        game.make_offer(100, "", "", "")


def trade_find(game, tid):
    from population import trade
    return trade.find(game.world, tid)


def test_private_offer_needs_a_named_nation(game):
    for nid in (0, 1):
        t = next(k for k, v in game.world["tiles"].items() if v["owner"] == nid and v["building"] is None)
        game.world["tiles"][t]["building"] = "market"
    with pytest.raises(GameError):
        game.make_offer(100, "", "wood 5", "", private=True)
    tid, text = game.make_offer(100, "Brask", "wood 5", "", private=True)
    assert "Private" in text and trade_find(game, tid)["private"]
    assert "(private)" in game.offer_line(trade_find(game, tid))
    assert "Offer %d from Aldmere" % tid in game.status(101)
    assert "Offer %d from" % tid not in game.status(102)


def test_help_works_before_any_game(tmp_path):
    from population.game import Game
    from population.store import Store
    fresh = Game(Store(str(tmp_path / "x.db")))
    assert fresh.rules is None and "peasant" in fresh.help("basics")


def test_economy_lists_only_what_your_land_makes(game):
    from population import infopage
    n = game.world["nations"][0]
    mine = [k for k in game.world["tiles"] if game.world["tiles"][k]["owner"] == 0]
    for k in mine:                                           # make everything you own plain field
        if not game.world["tiles"][k]["building"]:
            game.world["tiles"][k].update(terrain="field", oil=False)
    can = infopage.available(game.world, game.rules, 0)
    assert set(can) == {"food", "livestock"}
    eco = game.info_page(100, "economy")["fields"][0][1].splitlines()
    assert len(eco) == len(game.rules["resources"]) + 2                      # every resource, always: the page keeps its size
    assert "no land" not in next(l for l in eco if " food " in l) and "no land" in next(l for l in eco if " wood " in l)
    land = dict((a, b) for a, b, _ in game.info_page(100, "land")["fields"])
    assert "What your land can make" in land and "Stock" in land
    assert "food" in land["What your land can make"] and "wood" not in land["What your land can make"]


def test_rules_can_be_changed_after_open_before_start(tmp_path):
    g = Game(Store(str(tmp_path / "s.db")))
    with pytest.raises(GameError, match="admin open"):
        g.rule_rows()
    g.open_signup("feudalism")
    assert "right away" in g.queue_rule("fog", True)
    g.queue_rule("scarcity", 300)
    assert g.pending_rules == {} and g.rules["claim"]["scarcity_percent"] == 300
    for i, name in enumerate(["Aldmere", "Brask", "Corvain", "Dunmore"]):
        g.join(100 + i, name)
    g.start(6, seed=5)
    assert g.world["settings"]["fog"] is True               # the new game starts with the rules you set
    assert g.rules["claim"]["scarcity_percent"] == 300


def test_close_reopen_and_clear_signups(tmp_path):
    g = Game(Store(str(tmp_path / "c.db")))
    with pytest.raises(GameError):
        g.close_signups()
    g.open_signup("feudalism")
    g.join(1, "Aldmere")
    assert "closed (1 joined)" in g.close_signups()
    with pytest.raises(GameError, match="closed"):
        g.join(2, "Brask")
    assert Game(Store(str(tmp_path / "c.db"))).signups_closed is True      # survives a restart
    assert "open again (1 joined" in g.reopen_signups()
    g.join(2, "Brask")
    assert "cleared" in g.clear_signups()
    assert g.signups == [] and g.signups_closed is True
    with pytest.raises(GameError, match="closed"):
        g.join(3, "Corvain")
    g.reopen_signups()
    g.join(3, "Corvain")
    assert [x["name"] for x in g.signups] == ["Corvain"]
    g.open_signup("feudalism")                                              # a fresh /admin open starts over, open
    assert g.signups == [] and g.signups_closed is False


def test_tick_schedule(rules):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from population import schedule
    tz = "America/Denver"
    at = lambda d, h, m=0: datetime(2026, 11, d, h, m, tzinfo=ZoneInfo(tz)).timestamp()
    # 24 = daily at 02:00
    assert not schedule.is_due(at(12, 1, 59), at(11, 2, 1), 24, "02:00", tz)
    assert schedule.is_due(at(12, 2, 1), at(11, 2, 1), 24, "02:00", tz)
    assert not schedule.is_due(at(12, 5), at(12, 2, 1), 24, "02:00", tz)          # already ran today
    # any other number = hours after the last tick
    assert not schedule.is_due(at(12, 7, 59), at(12, 2), 6, "02:00", tz)
    assert schedule.is_due(at(12, 8, 1), at(12, 2), 6, "02:00", tz)
    # playtest minutes win only while the rule is at 24
    assert schedule.is_due(at(12, 5, 10), at(12, 5, 4), 24, "02:00", tz, "5")
    assert not schedule.is_due(at(12, 5, 10), at(12, 5, 4), 6, "02:00", tz, "5")
    from population import rulepanel
    assert "tick_hours" in rulepanel.keys(rules)                                 # and the admin can change it


def test_reset_rules_to_defaults(game):
    assert "already at its default" in game.reset_rules()
    game.queue_rule("scarcity", 500)
    game.queue_rule("expiry", 9)
    apply_now(game, "workers", 7)
    game.queue_rule("fog", True)
    assert "4 rules will go back" in game.reset_rules()      # workers (live), scarcity/expiry/fog (pending) all return
    game.run_tick()
    assert game.rules["workers_per_tile"] == 5 and game.rules["claim"]["scarcity_percent"] == 200
    assert game.rules["trade"]["offer_expires_ticks"] == 3 and game.world["settings"]["fog"] is False
    assert "already at its default" in game.reset_rules()


def test_reset_rules_before_start(tmp_path):
    g = Game(Store(str(tmp_path / "r.db")))
    g.open_signup("feudalism")
    g.queue_rule("scarcity", 700)
    assert "right away" in g.reset_rules() and g.rules["claim"]["scarcity_percent"] == 200


def test_caravan_rules_are_in_the_panel(game):
    keys = [r["key"] for r in game.rule_rows()]
    assert "caravans" in keys and "trade_speed" in keys
    assert game.rules["trade"]["caravans"] is False                          # off unless an admin turns it on
    apply_now(game, "caravans", True)
    assert game.rules["trade"]["caravans"] is True
    apply_now(game, "trade_speed", 3)
    assert game.rules["movement"]["trade_tiles_per_tick"] == 3
    with pytest.raises(GameError):
        game.queue_rule("trade_speed", 0)


def test_caravan_shows_on_the_tile_card_and_the_map(game):
    from population import mapnav, render, trade
    trade.send_caravan(game.world, 0, 1, {"wood": 5})
    k = game.world["caravans"][0]["tile"]
    assert "Caravan: Aldmere to Brask, carrying 5 wood." in mapnav.tile_card(game.world, game.rules, 0, k)["text"]
    png = render.render(game.world, game.rules, 0, center=k, radius=2)
    assert png[:4] == b"\x89PNG"
    json = __import__("json")
    json.dumps(game.world)


def test_help_mentions_caravans_only_when_on(game):
    pages = lambda: " ".join(game.help(t) for t in ("basics", "resources", "war", "winning", "commands")).lower()
    assert "caravan" not in pages()
    apply_now(game, "caravans", True)
    assert "caravan" in pages()


def test_rules_are_grouped_into_tabs(game):
    from population import rulepanel
    names = [t for t, _ in rulepanel.TABS]
    rows = game.rule_rows()
    assert {r["tab"] for r in rows} == set(names) - {"economy"}         # every tab has rules (the Economy tab only where there is an economy)
    assert sorted(rulepanel.keys(game.rules)) == sorted(k for t in names for k in rulepanel.keys(game.rules, t))
    assert "start_wood" in rulepanel.keys(game.rules, "start") and "caravans" in rulepanel.keys(game.rules, "trade")


def test_starting_stock_rule_changes_new_nations_only(game):
    old = dict(game.world["nations"][0]["resources"])
    apply_now(game, "start_wood", 55)
    assert game.rules["start"]["resources"]["wood"] == 55
    assert game.world["nations"][0]["resources"]["wood"] != 55          # the nations already playing keep their stock
    game.add_player(556, "Latecomer")
    assert game.world["nations"][game.nid(556)]["resources"]["wood"] >= 55 and old
    with pytest.raises(GameError):
        game.queue_rule("start_wood", 5000)


def test_reset_stock_gives_everyone_the_start_amounts(game):
    game.world["nations"][1]["resources"]["wood"] = 999
    text = game.reset_stock()
    assert "4 nations" in text
    start = game.rules["start"]["resources"]
    assert all(n["resources"] == {r: start.get(r, 0) for r in game.rules["resources"]} for n in game.world["nations"])
    assert any("reset your stockpile" in e for e in game.world["events"]["1"])


def test_reset_stock_uses_start_amounts_waiting_for_the_tick(game):
    game.queue_rule("start_wood", 77)
    game.reset_stock()
    assert all(n["resources"]["wood"] == 77 for n in game.world["nations"])
    assert game.rules["start"]["resources"]["wood"] != 77          # the rule itself still changes at the tick


def test_dms_are_off_until_a_player_opts_in(game, tmp_path):
    assert not game.wants_dm(100)
    game.set_dm(100, True)
    assert game.wants_dm(100) and not game.wants_dm(101)
    assert Game(game.store).wants_dm(100)          # survives a restart
    game.set_dm(100, False)
    assert not game.wants_dm(100)


def test_upgrade_through_the_game(game):
    nid = game.nid(100)
    k = next(k for k in W.owned(game.world, nid) if game.world["tiles"][k]["building"] is None)
    game.world["tiles"][k]["building"] = "home"
    game.world["nations"][nid]["resources"].update(wood=500, stone=500, tools=500, bricks=500)
    assert "level 2" in game.upgrade(100, k)
    with pytest.raises(GameError):
        game.upgrade(100, k)                        # already queued tonight
    with pytest.raises(GameError):
        game.upgrade(100, game.world["nations"][nid]["capital"])


def test_second_building_costs_more_when_queued(game):
    nid = game.nid(100)
    free = [k for k in W.owned(game.world, nid) if game.world["tiles"][k]["building"] is None]
    game.world["nations"][nid]["resources"].update(wood=500, stone=500, tools=500, bricks=500)
    first = game.build_price(nid, "home")
    game.build(100, free[0], "home")
    assert game.build_price(nid, "home")["wood"] > first["wood"]


# ---------- basic and advanced mode ----------

def _land_for_work(game, nid):
    """Give nation nid four empty tiles it owns: two forest, two field."""
    ks = [k for k in W.owned(game.world, nid) if game.world["tiles"][k]["building"] is None][:4]
    for k, terrain in zip(ks, ("forest", "forest", "field", "field")):
        game.world["tiles"][k]["terrain"], game.world["tiles"][k]["oil"] = terrain, False
    for k in W.owned(game.world, nid):
        if k not in ks and game.world["tiles"][k]["building"] is None:
            game.world["tiles"][k]["terrain"], game.world["tiles"][k]["oil"] = "field", False
    return ks


def _worked(game, nid):
    return {r: c for r, (c, _) in tick.work_plan(game.world, game.rules, game.world["nations"][nid]).items()}


def test_basic_is_the_default_and_advanced_orders_need_advanced(game):
    assert game.mode_of(100) == "basic"
    with pytest.raises(GameError):
        game.assign(100, "wood 4")
    army = next(a for a in game.world["armies"] if a["owner"] == 0)
    with pytest.raises(GameError):
        game.move(100, army["id"], game.world["nations"][0]["capital"], 1)
    assert "Advanced mode" in game.set_mode(100, "advanced")
    with pytest.raises(GameError):
        game.set_mode(100, "expert")


def test_admin_can_switch_advanced_off(game):
    game.store.set("settings", {"advanced_mode": "0"})
    with pytest.raises(GameError):
        game.set_mode(100, "advanced")


def test_exact_worker_counts_are_followed_in_advanced_mode_only(game):
    _land_for_work(game, 0)
    n = game.world["nations"][0]
    n["workers"] = 8
    n["priorities"].update(food=5, wood=0, stone=0, ore=0, oil=0, livestock=0)
    game.set_mode(100, "advanced")
    game.assign(100, "wood 3")
    assert _worked(game, 0).get("wood") == 3                      # by hand, even though wood priority is 0
    assert _worked(game, 0).get("food") == 5                      # the rest follow priorities
    game.set_mode(100, "basic")
    assert "wood" not in _worked(game, 0)                         # the counts are kept but not used
    game.set_mode(100, "advanced")
    assert _worked(game, 0).get("wood") == 3


def test_counts_over_tile_capacity_are_trimmed_and_zero_turns_off(game):
    ks = _land_for_work(game, 0)
    n = game.world["nations"][0]
    n["workers"] = 30
    game.set_mode(100, "advanced")
    game.assign(100, "wood 99, food 0")
    forest = [k for k in W.owned(game.world, 0) if game.world["tiles"][k]["terrain"] == "forest" and game.world["tiles"][k]["building"] is None]
    assert _worked(game, 0)["wood"] == len(forest) * game.rules["workers_per_tile"]
    assert "food" not in _worked(game, 0)
    game.assign(100, "auto")
    assert n["assign"] == {}


def test_assign_rejects_bad_input(game):
    game.set_mode(100, "advanced")
    for text in ("wood", "wood x", "gold 3", "wood -2"):
        with pytest.raises(GameError):
            game.assign(100, text)


def test_send_part_of_an_army(game):
    game.set_mode(100, "advanced")
    nid = 0
    army = next(a for a in game.world["armies"] if a["owner"] == nid)
    total = army["n"]
    dest = next(k for k in W.owned(game.world, nid) if k != army["tile"] and game.world["tiles"][k]["terrain"] != "water")
    with pytest.raises(GameError):
        game.move(100, army["id"], dest, total + 1)
    assert "from army" in game.move(100, army["id"], dest, 2)
    tick.apply_orders(game.world, game.rules, __import__("random").Random(1))
    mine = [a for a in game.world["armies"] if a["owner"] == nid]
    assert sum(a["n"] for a in mine) == total and len(mine) == 2
    assert sorted(a["n"] for a in mine) == [2, total - 2]
    assert [a for a in mine if a["dest"] == dest][0]["n"] == 2


def test_practice_game_survives_a_restart(tmp_path):
    from population.tutorial import Tutorial
    path = str(tmp_path / "7.db")
    t = Tutorial(7, seed=3, path=path)
    t.night()
    land = len(t.land())
    t.game.store.db.close()
    again = Tutorial(7, path=path)                      # the bot came back up
    assert again.nights == 1 and again.start_land == t.start_land and len(again.land()) == land
    again.night()
    assert again.game.world["tick"] == 2


def test_orders_list_and_cancel_one(game):
    game.train(100, 1)
    game.train(100, 1)
    text = game.orders(100)
    assert "1. Train 1" in text and "2. Train 1" in text
    with pytest.raises(GameError):
        game.cancel(100, 5)
    assert game.cancel(100, 1).startswith("Cancelled")
    assert game.orders(100).count("Train") == 1
    assert game.cancel(100) == "Cleared 1 queued order."
    assert game.orders(100) == "You have nothing queued for tonight."


def test_pact_news_is_dmed_to_players_who_opted_in(game):
    game.set_dm(101, True)                        # Brask opts in, Aldmere does not
    game.pact_propose(100, "Brask", "no attacks until night 30")
    got = game.take_notices()
    assert len(got) == 1 and got[0][0] == "101" and "proposes pact" in got[0][1]
    assert game.take_notices() == []
    game.set_dm(100, True)
    game.pact_accept(101, 1)
    assert [u for u, _ in game.take_notices()] == ["100"]
    game.pact_propose(100, "Corvain", "trade peace")      # Corvain never opted in
    assert game.take_notices() == []


def test_goods_go_by_choice_is_ignored_in_modes_without_trains(game):
    t = next(k for k, v in game.world["tiles"].items() if v["owner"] == 0 and v["building"] is None)
    game.world["tiles"][t]["building"] = "market"
    tid, _ = game.make_offer(100, "", "wood 5", "", by="train")      # feudalism has no trains: no error, no "by" on the offer
    assert "by" not in next(o for o in game.world["trades"] if o["id"] == tid)


def test_each_rank_has_its_own_colour(feud_rules):
    from population import views
    colours = [r["color"] for r in feud_rules["ranks"]]
    assert len(set(colours)) == len(colours) and all(c.startswith("#") and len(c) == 7 for c in colours)
    assert views.rank_color(feud_rules, "Duke") == "#8e5fd0" and views.rank_color(feud_rules, "Nobody") is None
