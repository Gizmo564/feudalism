"""Text that teaches the game: /help pages, the welcome messages, and tutorial hints.
Numbers come from the ruleset, so they stay right when the rules change. No Discord code here."""
from . import advice, victory, world as W

HELP_TABS = ("basics", "resources", "goods", "modes", "war", "winning", "commands")


def claim_text(rules):
    c = rules["claim"]
    if c.get("share_percent"):
        least = ", ".join("%d %s" % (v, k) for k, v in c["share_min"].items() if v)
        return ("Claiming land: %d%% of the wood and %d%% of the stone you hold (and %d%% more for each tile you own), never less than %s. "
                "Land gets dearer as the map fills up and cheaper when it grows." % (
                    c["share_percent"], c.get("share_stone_percent", c["share_percent"]), c.get("share_per_tile", 0), least))
    cost = lambda d: ", ".join("%d %s" % (v, k) for k, v in d.items())
    return ("Claiming land: %s, plus %s for each tile you own. Land gets dearer as the map fills up and cheaper when it grows." % (
        cost(c["base"]), cost(c["per_tile"])))


def words(rules):
    t = rules.get("terms", {})
    return t.get("worker", "worker"), t.get("soldier", "soldier"), t.get("nation", "nation")


def cost(c):
    return advice.fmt(c)


def basics(rules):
    worker, soldier, nation = words(rules)
    s = rules["start"]
    if rules.get("peace"):
        return "\n".join([
            "**How it works**",
            "Everyone lives in one country, %s, at peace. There are no armies, no fighting and no winner." % rules.get("country", {}).get("name", "the country"),
            "The game runs once a night. During the day you give orders; at night they all happen together.",
            "Each night: orders run (claims, builds), then your %ss work, eat, and your people grow." % worker,
            "",
            "You start with a home tile, %d %ss and a few fields." % (s["workers"], worker),
            "",
            "**Your first night**",
            "1. Open /zoom, pick a tile with an outline, press Claim. Land is bought with coins; public land is not for sale.",
            "2. Open /info, then the Economy tab, and put some %ss on coins (wages) so you can afford more land." % worker,
            "3. When your %ss near your housing limit, build a home." % worker,
            "4. Check /report in the morning, and /dms on to get it sent to you.",
            "",
            "/info tells you what needs attention. Stuck? Everything is in /help.",
        ])
    return "\n".join([
        "**How it works**",
        "The game runs once a night. During the day you give orders; at night they all happen together.",
        "Each night: orders run (claims, builds, training), armies move and fight, then your %ss work, eat, and your people grow." % worker,
        "",
        "You start with a capital, %d %ss, %d %ss and a few fields." % (s["workers"], worker, s["soldiers"], soldier),
        "",
        "**Your first night**",
        "1. Open /zoom, pick a tile with an outline, press Claim.",
        "2. Open /info, then the Economy tab, and choose what your %ss work on." % worker,
        "3. When your %ss near your housing limit, build a home." % worker,
        "4. Check /report in the morning to see what happened.",
        "5. Turn on /dms so the bot sends you your night, pact and trade offers each morning, with buttons to answer them.",
        "",
        "/info tells you what needs attention. Stuck? Everything is in /help.",
    ])


def resources(rules):
    worker, soldier, _ = words(rules)
    lines = ["**What land makes**"]
    for terrain, spec in rules["terrain"].items():
        if spec["produces"]:
            lines.append("%s: %s" % (terrain, ", ".join(spec["produces"])))
    lines.append("Oil comes only from oil deposits (1 in about %d land tiles)." % rules["oil_deposit_one_in"])
    if rules.get("wages"):
        lines.append("Coins are earned as wages: %ss on your %s earn %d coin each a night. Trade them for goods with /trade." % (
            worker, " or ".join(rules["wages"]["buildings"]), rules["yield_per_worker"]["coin"]))
    lines += ["", "Up to %d %ss work one tile. Each makes: %s." % (
        rules["workers_per_tile"], worker, ", ".join("%d %s" % (v, k) for k, v in rules["yield_per_worker"].items()
                                                      if k not in rules.get("refine", {}))),
        "Food: every person eats %d a night. Without it people starve. Livestock counts as %d food when you run short." % (
            rules["eat_per_person"], rules["food_value"].get("livestock", 1)),
        "", "**What things cost**",
        claim_text(rules),
        "Only %d claim a night." % rules["claim"]["per_tick"]]
    workshops = {spec["building"] for spec in rules.get("refine", {}).values()}
    for name, spec in rules["buildings"].items():
        if name in workshops:
            continue
        effect = []
        if spec.get("houses_workers"):
            effect.append("houses %d %ss" % (spec["houses_workers"], worker))
        if spec.get("houses_soldiers"):
            effect.append("houses %d %ss" % (spec["houses_soldiers"], soldier))
        if spec.get("defense_percent"):
            effect.append("+%d%% defence" % spec["defense_percent"])
        if name == "market":
            effect.append("lets you trade")
        lines.append("%s: %s%s" % (name.capitalize(), cost(spec["cost"]), " (%s)" % ", ".join(effect) if effect else ""))
        for i, up in enumerate(spec.get("upgrades", []), 2):
            gain = ["houses %d %ss" % (up[k], worker if k == "houses_workers" else soldier) for k in ("houses_workers", "houses_soldiers") if k in up]
            lines.append("  Level %d: %s (%s)" % (i, cost(up["cost"]), ", ".join(gain)))
    rise = rules.get("build", {}).get("rise_percent", 0)
    if rise:
        lines.append("Each building of a kind you already own makes the next one %d%% dearer. Upgrade with /upgrade or from the tile card." % rise)
    cap = rules["capital"]
    if rules.get("peace"):
        lines.append("Your home tile houses %d %ss." % (cap["houses_workers"], worker))
    else:
        lines.append("Your capital houses %d %ss and %d %ss and gets +%d%% defence." % (
            cap["houses_workers"], worker, cap["houses_soldiers"], soldier, cap["defense_percent"]))
    lines += ["", "**Priorities** (0 to 5) say how your %ss are shared between resources. Only the proportions matter." % worker]
    fuel = rules.get("fuel")
    if fuel:
        lines += ["", "**Fuel**: every %s working in a workshop burns %d power a night, coal first, then oil. %s. Short of fuel, workshops make less." % (
            worker, fuel["per_worker"], ", ".join("1 %s = %d power" % (r, p) for r, p in sorted(fuel["power"].items(), key=lambda x: x[1])))]
    if rules["movement"].get("rail_steps"):
        lines += ["", "**Rails**: armies on your own track and trade caravans on any connected rails (other nations' too) go %d extra tiles a night." % rules["movement"]["rail_steps"]]
    return "\n".join(lines)


def goods(rules):
    worker, _, _ = words(rules)
    refine = rules.get("refine", {})
    if not refine:
        return "This ruleset has no refined goods."
    lines = ["**Refined goods**",
             "A workshop turns raw resources into a refined good. It makes nothing until %ss work in it: %d slots, 1 good per %s a night, "
             "never more than the inputs in your store allow. A new workshop starts on priority 2; change it in /info or /assign. "
             "/upgrade adds slots (up to 5)." % (worker, rules["refine_slots"], worker), ""]
    for good, spec in refine.items():
        lines.append("%s: %s makes it from %s. Build cost: %s." % (
            good.capitalize(), spec["building"].capitalize(), " + ".join("%d %s" % (v, k) for k, v in spec["inputs"].items()),
            cost(rules["buildings"][spec["building"]]["cost"])))
    lines += ["",
              "Tools, steel and bricks are needed for upgrades (see the resources page). Provisions feed faster growth: each one adds a spare %s "
              "on a night your %ss are growing, up to double the usual growth." % (worker, worker),
              "Nobody has to make everything. Specialise and trade at a market."]
    if "port" in rules["buildings"]:
        lines += ["", "**Ports**: build one on water that touches your land or another of your ports (you need a market; it costs %s). "
                  "Armies can walk over ports and your land can grow across them. Each army trip over ports costs %d wood for a boat. "
                  "Wide water needs a chain of ports. An enemy who captures a port wrecks it. Admins can make trade across water need a port on one or both sides." % (
                      cost(rules["buildings"]["port"]["cost"]), rules.get("port", {}).get("boat_wood", 0))]
    return "\n".join(lines)


def modes(rules):
    worker, soldier, _ = words(rules)
    return "\n".join([
        "**Basic and advanced mode**",
        "Each player picks their own with /mode. Everyone starts on basic. Your own choice is the only one that matters to you.",
        "",
        "**Basic**",
        "Priorities (0 to 5) decide who works on what. Set them in /info. Only the proportions count. Nothing else to manage.",
        "",
        "**Advanced**",
        "/assign sets an exact number of %ss on a resource, like 'food 8, wood 4'. A tile holds %d %ss, so you can't put more on a resource than your tiles for it can hold; /info shows what is actually working." % (worker, rules["workers_per_tile"], worker),
        "Resources you don't give a count keep following your priorities. A count of 0 turns that resource off. '/assign auto' clears every count.",
        "/move takes an optional count, so you can send part of an army and leave the rest.",
        "",
        "Your counts are kept if you switch back to basic, but only the mode you are in runs. An admin can switch advanced off for the whole server.",
    ])


def war(rules):
    if rules.get("peace"):
        return "**No war here**\nThis mode has no armies and no fighting. Nobody can take your land; you only gain land by claiming free tiles. If two people claim the same free tile in one night, the first order processed gets it."
    worker, soldier, _ = words(rules)
    steps = rules["movement"].get("army_steps_on_own_land", 1)
    c = rules["combat"]
    rolls = c["roll_percent"]
    return "\n".join([
        "**Armies**",
        "/train turns %ss into %ss (each costs %s and a %s) and needs room in your barracks or capital." % (worker, soldier, cost(rules["soldier"]["train_cost"]), worker),
        "In /zoom, pick a tile and press Send army. Armies move %s a night%s." % (
            "one tile" if steps == 1 else "%d tiles" % steps, "" if steps == 1 else " over your own land (one tile elsewhere)"),
        "",
        "**Fighting**",
        "An army that walks onto enemy land attacks. Each side's strength is its %ss times a random %d-%d%%." % (
            soldier, min(rolls), max(rolls)),
        "Defenders get bonuses: terrain (%s), walls, and the capital. A tie goes to the defender. Both sides lose %ss." % (
            ", ".join("%s +%d%%" % (k, v["defense_percent"]) for k, v in rules["terrain"].items() if v["defense_percent"]), soldier),
        *(["Capture a capital and you take all the rest of that nation's land too, and it is out of the game."]
          if rules["combat"].get("capital_takes_all_land") else []),
        "",
        "**Oil**",
        "Armies on your own land cost nothing. Armies on land that isn't yours cost 1 oil per %d %ss a night. "
        "If you run short, each army abroad loses %d%% of its %ss." % (
            rules["oil_upkeep"]["soldiers_per_oil"], soldier, rules["oil_upkeep"]["shortfall_loss_percent"], soldier),
        *(["Steel soldiers: with a barracks at level %d, /train with steel on makes soldiers that cost %d extra steel and fight %d%% stronger. "
           "They march as their own armies, drawn as diamonds." % (rules["steel_soldiers"]["min_barracks_level"], rules["steel_soldiers"]["steel"],
                                                                    rules["steel_soldiers"]["bonus_percent"])]
          if rules.get("steel_soldiers", {}).get("enabled") else []),
        *(["Units (/train unit; each needs its workshop): " + "; ".join(
            "%s +%s, x%g%s" % (u, cost(c["cost"]).replace(" machine_parts", " parts"), c["strength_percent"] / 100,
                               ", ignores walls" if c.get("ignore_defences") else ", rails only, hauls trade goods and armies" if c.get("rail_only") else "")
            for u, c in rules["units"].items()) + "."]
          if rules.get("units") else []),
        "Two nations claiming the same free tile in one night makes it contested: each can give up or fight (/contest or the announcement buttons). "
        "Fighters duel with the soldiers within 3 tiles; no answer counts as fight.",
        "",
        "**Trade**",
        "/trade needs a Market on both sides. Name a nation, or leave 'to' empty to post on the trade board for anyone. Offers expire after %d nights; goods take time to arrive." % rules["trade"]["offer_expires_ticks"],
        *(["Goods travel as caravans over land. An army of a third nation that stands on one captures it, so guard the road."]
          if rules["trade"].get("caravans") else []),
        "/pact writes a promise between two nations on the public record. The game never enforces it; breaking one is announced.",
    ])


def winning(rules):
    if rules.get("peace"):
        return "**There is no winner**\nThis is an economy game about living together in one country. Nobody wins and the game keeps running until the admins end it."
    v = rules["victory"]
    lines = ["**How to win**"]
    parts = []
    if v["land_share_percent"] is not None:
        parts.append("%d%% of all land" % v["land_share_percent"])
    if v["population_share_percent"] is not None:
        parts.append("%d%% of all people" % v["population_share_percent"])
    if v["stock_share_percent"] is not None:
        parts.append("%d%% of all stored goods" % v["stock_share_percent"])
    if v.get("output_share_percent") is not None:
        parts.append("%d%% of all factory output (machine parts and engines made in a night)" % v["output_share_percent"])
    lines.append("Hold %s for %d nights in a row." % (" or ".join(parts), v["hold_ticks"]))
    if v.get("land_share_decay_per_tick") and v["land_share_percent"] is not None:
        lines.append("From night %d the land bar falls %d%% a night, down to a floor of %.1f times a fair share, so games always finish." % (
            v.get("land_share_decay_start", 0), v["land_share_decay_per_tick"], v.get("land_share_floor_multiple", 1)))
    if v["last_nation_standing"]:
        lines.append("The last nation standing also wins.")
    if "ranks" in rules:
        lines += ["", "**Titles** (by share of all land; you get a Discord role)"]
        lines.append(", ".join("%s %d%%" % (r["title"], r["min_land_percent"]) for r in rules["ranks"]))
    return "\n".join(lines)


def commands(rules):
    peace = bool(rules.get("peace"))
    return "\n".join([
        "**Commands**",
        "/zoom - your map: pan, zoom, pick a tile, claim, build" + ("" if peace else ", send armies"),
        "/map - the whole map",
        "/info - your nation in detail: switch mode, set priorities or exact counts, train soldiers",
        "/report - what happened to you last night",
        "/status - a quick summary",
        "/standings - who is ahead",
        ("/claim, /build, /upgrade, /priorities - the typed versions of orders" if peace else "/claim, /build, /upgrade, /train, /move, /priorities - the typed versions of orders"),
        *([] if peace else ["/contest - give up or fight for a tile you and someone else claimed the same night"]),
        "/play - the clickable map (Activity)",
        "/mode basic|advanced - advanced adds /assign (exact workers per resource)" + ("" if peace else " and /move with a count (send part of an army)"),
        *(["/autorefine on|off - workshops work whenever their inputs are in store"] if rules.get("refine") else []),
        *(["/board, /disembark - armies ride trains (not across a border)"]
          if any(c.get("rail_only") for c in rules.get("units", {}).values()) else []),
        "/dms on|off - the bot DMs you your night report, pact proposals and trade offers (with buttons to answer); off until you turn it on, and worth turning on",
        "/orders - see what you have queued for tonight",
        "/cancel - cancel one queued order by its number, or all of them",
        "/trade, /offers, /accept, /decline - deals with other players (open offers appear on the trade board)",
        *(["/country, /richest, /loan, /repay - the country's numbers, the wealth leaderboard, borrowing"] if "economy" in rules else []),
        "/pact propose|accept|decline|break|list - recorded promises",
        "/tutorial - practise in a private test game",
    ])


def economy_page(rules):
    "The economy as this mode's settings describe it, in words."
    from . import economy as eco
    e, cur = rules["economy"], eco.currency(rules)
    lines = ["**The economy**"]
    m = e["money"]
    lines.append("Money: %s%s%s." % (
        "%ss" % cur if cur else "none - trade goods for goods",
        ", prices rise %d%% a night" % m["inflation_percent"] if m["inflation_percent"] else "",
        ", savings lose %d%% a night" % m["coin_decay_percent"] if m["coin_decay_percent"] else ""))
    if cur and m["max_price_per_unit"]:
        lines.append("Price control: at most %d %ss per unit of goods in a trade." % (m["max_price_per_unit"], cur))
    lines.append("You are a citizen if you have the server's citizen role; there is no /join.")
    lines.append({"price": "Land is bought with the claim price%s." % (", which goes into the national treasury" if e["land"]["proceeds"] == "treasury" else ""), "free": "Land is free to claim.",
                  "closed": "Land cannot be claimed by players."}[e["land"]["claims"]])
    own = e["ownership"]["default"]
    if own["owner"] < 100:
        lines.append("What you make: %d%% is yours, %d%% goes to the national treasury, %d%% is shared by every citizen." % (
            own["owner"], own["treasury"], own["commons"]))
    for name in eco.TAXES:
        t = e["taxes"][name]
        if t["brackets"] or t["rate_percent"]:
            how = "brackets " + ", ".join("%d%% from %d" % (r, a) for a, r in t["brackets"]) if t["brackets"] else "%d%%" % t["rate_percent"]
            lines.append("%s tax: %s, paid in %s." % (name.capitalize(), how, eco.tax_res(rules, name) or "goods"))
    lab = e["labor"]
    if lab["basic_income"]:
        lines.append("Basic income: %d %s each night for every citizen, from the treasury." % (lab["basic_income"], lab["paid_in"] or cur))
    if lab["unemployment_benefit"]:
        lines.append("Unemployment benefit: %d %s a night for each worker with no work." % (lab["unemployment_benefit"], lab["paid_in"] or cur))
    b = e["banks"]
    if b["enabled"] and cur:
        lines.append("Loans (/loan, /repay): up to %d %ss, %d%% interest a night, %d%% paid back automatically." % (
            b["max_loan"], cur, b["interest_percent"], b["repay_percent"]))
    lines += ["", "/country shows the country's numbers and /richest the wealth leaderboard."]
    return "\n".join(lines)


def help_tabs(rules):
    return HELP_TABS + (("economy",) if "economy" in rules else ())


PAGES = {"economy": economy_page, "basics": basics, "resources": resources, "goods": goods, "modes": modes, "war": war, "winning": winning, "commands": commands}


def help_page(rules, tab):
    return PAGES[tab](rules)


def welcome(rules, name):
    """Private message after /join."""
    worker, soldier, nation = words(rules)
    return "\n".join([
        "You are in as **%s**. Here is what happens next:" % name,
        "- When the game starts you get a capital, a few fields, %d %ss and %d %ss." % (
            rules["start"]["workers"], worker, rules["start"]["soldiers"], soldier),
        "- Every night the game runs. You give orders during the day.",
        "- Use /help for the rules in seven short pages, or /tutorial to practise first.",
        "- Tip: type /dms on and the bot will DM you each night's report, pact proposals and trade offers, with buttons to answer them.",
    ])


def started(world, rules, nid):
    """Message for a player when the game begins."""
    n = world["nations"][nid]
    return "\n".join([
        "The game has begun! **%s** has its capital at %s." % (n["name"], n["capital"]),
        "Try this first: /zoom, pick an outlined tile and claim it. Then open /info for what to do next, and /help for the rules.",
        "Tip: /dms on makes the bot DM you each night's report, pact proposals and trade offers, with buttons to answer them.",
    ])


def report(world, rules, nid, row, events):
    """What happened to one nation during the last night."""
    n = world["nations"][nid]
    worker, soldier, _ = words(rules)
    if not n["alive"]:
        return "**%s** has fallen. You are now a spectator." % n["name"]
    if row is None:
        return "No night has passed yet."
    lines = ["**%s - night %d**" % (n["name"], row["tick"])]
    land_now = len(W.owned(world, nid))
    people_now = n["workers"] + W.soldiers(world, nid)

    def delta(before, after):
        return "%d (%+d)" % (after, after - before) if after != before else str(after)

    lines.append("Land: %s | %ss: %s | %ss: %s" % (delta(row["land"], land_now), worker.capitalize(),
                 delta(row["workers"], n["workers"]), soldier.capitalize(), delta(row["soldiers"], W.soldiers(world, nid))))
    changes = []
    for r in rules["resources"]:
        b, a = row["res"].get(r, 0), n["resources"].get(r, 0)
        if a != b:
            changes.append("%s %d -> %d (%+d)" % (r, b, a, a - b))
    lines.append("Stock: " + (", ".join(changes) if changes else "no change"))
    if events:
        lines += ["", "**What happened**"] + ["- " + e for e in events[:15]]
    else:
        lines.append("Nothing else happened.")
    return "\n".join(lines)
