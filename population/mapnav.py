"""Logic behind the interactive map: panning, which tiles to offer, and what you can do on a tile.
No Discord code here, so it can be tested on its own."""
from . import advice, trade, views, world as W
from .hexes import parse, neighbors, distance, within
from .tick import build_cost, claim_cost, foreign_army_on, port_problem, rail_site_problem, upgrade_of

DIRS = {"nw": (0, -1), "ne": (1, -1), "w": (-1, 0), "e": (1, 0), "sw": (-1, 1), "se": (0, 1)}


def shift(world, center, direction, steps=2):
    """Move the view up to `steps` tiles in a direction, stopping at the map edge."""
    dq, dr = DIRS[direction]
    q, r = parse(center)
    for n in range(steps, 0, -1):
        k = "%d,%d" % (q + dq * n, r + dr * n)
        if k in world["tiles"]:
            return k
    return center


def claimable(world, nid):
    return {n for k in W.owned(world, nid) for n in neighbors(k) if W.is_free_land(world, n)}


def pick_options(world, rules, nid, center, radius, limit=25):
    """Tiles in view for the dropdown: claimable first, then your own, then the rest. (key, description)."""
    info = {v["k"]: v for v in views.map_view(world, rules, nid)}
    can = claimable(world, nid)
    rows = []
    for k in within(center, radius):
        v = info.get(k)
        if v is None or (v["terrain"] == "water" and not v["building"] and not (v["visible"] and port_problem(world, rules, nid, k) is None)):
            continue
        if v["terrain"] == "water" and not v["building"]:
            rank, text = 0, "water - you can build a port here"
        elif v["terrain"] == "water":
            rank, text = (1, "your port") if v["owner"] == nid else (2, "port of " + world["nations"][v["owner"]]["name"])
        elif k in can:
            rank, text = 0, "free - you can claim it"
        elif v["owner"] == nid:
            rank, text = 1, "yours" + (" - " + v["building"] if v["building"] else " - empty")
        elif not v["visible"]:
            rank, text = 3, "unknown"
        elif v["owner"] is None:
            rank, text = 2, "public land" if world["tiles"][k].get("public") else "free land"
        else:
            rank, text = 2, "owned by " + world["nations"][v["owner"]]["name"]
        rows.append((rank, distance(center, k), k, "%s, %s" % (v["terrain"], text)))
    rows.sort()
    return [(k, text) for _, _, k, text in rows[:limit]]


def building_notes(world, rules):
    """One plain sentence per building saying what it does, built from the rules (shown as a hover in the Activity)."""
    word = lambda r: r.replace("_", " ")
    out = {}
    for b, spec in rules["buildings"].items():
        bits = []
        if spec.get("houses_workers"):
            bits.append("Houses %d people who work and eat." % spec["houses_workers"])
        if spec.get("houses_soldiers"):
            bits.append("Houses %d soldiers." % spec["houses_soldiers"])
        if spec.get("defense_percent"):
            bits.append("Soldiers defending this tile fight %d%% stronger." % spec["defense_percent"])
        refine = rules.get("refine", {})
        for good, r in refine.items():
            if r["building"] == b:
                bits.append("Workers here make %s from %s (a few job slots; it only works when the inputs are in store)." % (
                    word(good), ", ".join("%d %s" % (n, word(i)) for i, n in r["inputs"].items())))
                if r.get("output"):
                    bits.append("What it makes counts as factory output, a way to win.")
        for u, c in rules.get("units", {}).items():
            if c.get("building") == b:
                bits.append("Needed to train %ss." % u)
        if b == "market":
            bits.append("Needed on both sides to trade.")
        if b == "port":
            bits.append("Armies and your land can cross water here.")
        if b == "rail":
            bits.append("Armies move quickly along connected rails. Trains run on any nation's rails. Can be laid on free land next to your line.")
        out[b] = " ".join(bits)
    out["capital"] = "Your capital: it houses people and soldiers, defends well, and is the station trains and caravans start from."
    return out


def tile_card(world, rules, nid, k):
    """What a tile is and what you can do there: {"text", "can_claim", "builds", "can_move", "claim_cost",
    "claim_missing", "claim_queued", "build_cost", "build_missing"}. "missing" is what you can't pay yet."""
    info = {v["k"]: v for v in views.map_view(world, rules, nid)}
    v = info.get(k)
    if v is None:
        return {"notes": {}, "text": "No such tile.", "can_claim": False, "builds": [], "can_move": False,
                "claim_cost": {}, "claim_missing": {}, "claim_queued": False, "build_cost": {}, "build_missing": {}, "upgrade": None}
    if not v["visible"]:
        return {"notes": {}, "text": "**%s** - fogged, you can't see it." % k, "can_claim": False, "builds": [], "can_move": False,
                "claim_cost": {}, "claim_missing": {}, "claim_queued": False, "build_cost": {}, "build_missing": {}, "upgrade": None}
    lines = ["**%s** - %s" % (k, v["terrain"])]
    if v["oil"]:
        lines[0] += ", oil deposit"
    if v["owner"] is None:
        lines.append(("Public land - not for sale." if world["tiles"][k].get("public") else "Free land.")
                     if v["terrain"] != "water" else "Water - nobody can claim it.")
    else:
        lines.append("Owned by %s%s." % (world["nations"][v["owner"]]["name"], " (you)" if v["owner"] == nid else ""))
    if v["building"]:
        lines.append("Building: %s." % v["building"])
    for c in views.caravans_view(world, rules, nid):
        if c["tile"] == k:
            names = world["nations"]
            lines.append("Caravan: %s to %s%s." % (names[c["from"]]["name"], names[c["to"]]["name"],
                                                    ", carrying " + trade.cargo(c["res"]) if "res" in c else ""))
    can_claim = k in claimable(world, nid)
    have = advice.available(world, rules, nid)
    cost = claim_cost(world, rules, nid)
    if can_claim:
        lines.append("Claim cost: " + advice.fmt(cost) + ".")
    builds = []
    queued = {}
    for o in world["orders"]:
        if o["nation"] == nid and o["type"] == "build":
            queued[o["building"]] = queued.get(o["building"], 0) + 1
    prices = {b: build_cost(world, rules, nid, b, queued.get(b, 0)) for b in rules["buildings"]}
    if v["owner"] == nid and v["building"] is None and not foreign_army_on(world, k, nid):
        builds = [b for b in rules["buildings"] if b != "port"]
        lines.append("Build: " + "; ".join("%s (%s)" % (b, ", ".join("%d %s" % (n, r) for r, n in prices[b].items()))
                                            for b in builds) + ".")
    if v["owner"] is None and v["terrain"] != "water" and not v["building"] and "rail" in rules["buildings"] \
            and rail_site_problem(world, rules, nid, k) is None and not foreign_army_on(world, k, nid):
        builds = ["rail"]
        lines.append("Build: rail (%s). Track over free land stays unclaimed and links your lines." % ", ".join(
            "%d %s" % (n, r) for r, n in prices["rail"].items()))
    if v["terrain"] == "water" and not v["building"] and "port" in rules["buildings"]:
        problem = port_problem(world, rules, nid, k)
        if problem is None:
            builds = ["port"]
            lines.append("Build: port (%s). Armies can cross this tile, and your land can grow across it." % ", ".join(
                "%d %s" % (n, r) for r, n in prices["port"].items()))
        else:
            lines.append("No port here: %s." % problem)
    upgrade = None
    up = upgrade_of(rules, world["tiles"][k]) if v["owner"] == nid and not foreign_army_on(world, k, nid) else None
    if up:
        level = W.level_of(world["tiles"][k])
        queued_up = any(o["nation"] == nid and o["type"] == "upgrade" and o.get("tile") == k for o in world["orders"])
        upgrade = {"level": level + 1, "cost": up["cost"], "missing": advice.shortfall(have, up["cost"]), "queued": queued_up,
                   "gives": {key: val for key, val in up.items() if key != "cost"}}
        lines.append("Upgrade to level %d: %s." % (level + 1, ", ".join("%d %s" % (n, r) for r, n in up["cost"].items())))
    return {"notes": building_notes(world, rules), "text": "\n".join(lines), "can_claim": can_claim, "builds": builds, "can_move": v["terrain"] != "water" or v["building"] == "port",
            "claim_cost": cost, "claim_missing": advice.shortfall(have, cost),
            "claim_queued": advice.claim_queued(world, nid) >= rules["claim"]["per_tick"],
            "build_cost": {b: prices[b] for b in builds},
            "build_missing": {b: advice.shortfall(have, prices[b]) for b in builds},
            "upgrade": upgrade}


def my_armies(world, nid):
    return [a for a in world["armies"] if a["owner"] == nid]
