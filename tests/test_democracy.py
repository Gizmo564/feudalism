import os

import pytest

from population import guide, ruleset, tick, victory, world as W
from population.game import Game, GameError
from population.store import Store

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rules", "democracy.json")


@pytest.fixture
def rules():
    return ruleset.load(PATH)


@pytest.fixture
def game(tmp_path):
    g = Game(Store(str(tmp_path / "d.db")))
    g.open_signup("democracy")
    for i, name in enumerate(["Ada", "Ben", "Cy"]):
        g.join(100 + i, name)
    g.start(6, seed=4)
    return g


def test_the_mode_is_listed_and_loads(rules):
    assert "democracy" in Game.modes() and rules["peace"] and rules["country"]["name"]


def test_citizens_start_with_no_soldiers_and_no_barracks(game):
    w = game.world
    assert w["armies"] == [] and all(W.soldiers(w, n["id"]) == 0 for n in w["nations"])
    assert "barracks" not in game.rules["buildings"] and "wall" not in game.rules["buildings"]


def test_there_are_no_armies_or_fighting(game):
    with pytest.raises(GameError):
        game.train(100, 1)
    with pytest.raises(GameError):
        game.move(100, 1, "0,0")
    with pytest.raises(ValueError):
        tick.queue(game.world, game.rules, 0, {"type": "train", "n": 1})


def test_nobody_wins_however_big(game):
    w = game.world
    for k, t in w["tiles"].items():
        if t["terrain"] != "water":
            t["owner"] = 0                                   # one citizen owns everything for many nights
    for _ in range(12):
        assert victory.check(w, game.rules) is None
    for _ in range(3):
        game.run_tick()
    assert w["winner"] is None


def test_same_tile_claimed_twice_goes_to_one_citizen_without_a_duel(game):
    from population.hexes import neighbors
    w = game.world
    free = next(k for k in sorted(w["tiles"]) if W.is_free_land(w, k)
                and sum(1 for m in neighbors(k) if W.is_free_land(w, m)) >= 2)
    a, b = [m for m in neighbors(free) if W.is_free_land(w, m)][:2]
    w["tiles"][a]["owner"], w["tiles"][b]["owner"] = 0, 1          # one citizen on each side of the tile
    for n in (0, 1):
        w["nations"][n]["resources"].update(wood=500, stone=500, coin=500)
    game.claim(100, free)
    game.claim(101, free)
    game.run_tick()
    assert w["tiles"][free]["owner"] in (0, 1) and not w.get("contested")


def test_help_pages_say_there_is_no_war_or_winner(rules):
    assert "no winner" in guide.help_page(rules, "winning").lower()
    assert "no armies" in guide.help_page(rules, "war").lower()
    assert all(len(guide.help_page(rules, t)) < 1800 for t in guide.HELP_TABS)
    assert "army" not in guide.help_page(rules, "commands").lower()


def test_workers_earn_coins_as_wages_and_coins_trade(game):
    w, r = game.world, game.rules
    n = w["nations"][0]
    assert n["resources"]["coin"] == r["start"]["resources"]["coin"] > 0
    n["priorities"] = {k: 0 for k in n["priorities"]}
    n["priorities"]["coin"] = 5                                       # everyone takes a wage job
    before = n["resources"]["coin"]
    game.run_tick()
    assert n["resources"]["coin"] > before                             # earned at the capital, which employs workers
    for nid in (0, 1):                                                 # trade coins for goods through a market
        t = next(k for k, v in w["tiles"].items() if v["owner"] == nid and v["building"] is None)
        w["tiles"][t]["building"] = "market"
    tid, _ = game.make_offer(100, "Ben", "coin 5", "wood 3")
    assert tid is not None


def test_other_modes_have_no_coins(rules):
    from population import ruleset as rs
    base = os.path.dirname(PATH)
    for m in ("population", "feudalism", "industrialism"):
        r = rs.load(os.path.join(base, m + ".json"))
        assert "coin" not in r["resources"] and "wages" not in r


def test_land_is_bought_with_coins(game):
    w, r = game.world, game.rules
    cost = tick.claim_cost(w, r, 0)
    assert set(cost) == {"coin"} and cost["coin"] > 0
    n = w["nations"][0]
    n["resources"]["coin"] = 0
    free = sorted(game_frontier(game, 0))[0]
    with pytest.raises(GameError):
        game.claim(100, free)                                     # no coins, no land
    n["resources"]["coin"] = cost["coin"]
    game.claim(100, free)
    game.run_tick()
    assert w["tiles"][free]["owner"] == 0 and n["resources"]["coin"] < cost["coin"] + 1


def game_frontier(game, nid):
    from population import advice
    return advice.free_frontier(game.world, nid)


def test_public_land_is_not_for_sale(game):
    w = game.world
    public = [k for k, t in w["tiles"].items() if t.get("public")]
    total = sum(1 for t in w["tiles"].values() if t["terrain"] != "water")
    assert public and len(public) <= total // 5
    assert all(t["owner"] is None for k, t in w["tiles"].items() if t.get("public"))
    assert not set(public) & {k for n in (0, 1, 2) for k in game_frontier(game, n)}
    from population import mapnav
    w["settings"]["fog"] = False
    assert "Public land" in mapnav.tile_card(w, game.rules, 0, public[0])["text"]
