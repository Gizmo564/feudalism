"""The customizable economy: money, land, who keeps what is made, taxes, a national treasury, benefits and loans.
Every number lives in rules["economy"] (anything left out uses DEFAULTS below), so one engine can run a capitalist,
mixed, socialist or barter economy. A mode with no "economy" block is untouched. No Discord code here."""
import copy

TAX = {"rate_percent": 0, "brackets": [], "in": None}        # brackets: [[from amount, rate %], ...] (marginal); None = the currency
DEFAULTS = {
    "money": {"currency": "coin", "enabled": True,          # enabled false: barter only, nobody may offer or ask for coins
              "inflation_percent": 0,                       # prices of land and buildings rise this % every tick
              "coin_decay_percent": 0,                      # coins held lose this % every tick
              "max_price_per_unit": 0},                     # a trade may ask at most this many coins per unit of goods (0 = no limit)
    "land": {"claims": "price",                             # price: pay the claim cost; free: no cost; closed: players cannot claim
             "price_percent": 100,                          # the claim cost is multiplied by this
             "value": 10,                                   # what a tile counts for in property tax and wealth
             "proceeds": "nowhere"},                        # what the claim price pays into: treasury, or nowhere (it is simply spent)
    "ownership": {"default": {"owner": 100, "treasury": 0, "commons": 0},   # who gets what is produced, in %
                  "resources": {}},                         # per resource, same shape, e.g. {"food": {"owner": 50, "treasury": 50, "commons": 0}}
    "labor": {"wage_buildings": None,                       # None: the ruleset's wages.buildings
              "basic_income": 0, "unemployment_benefit": 0,   # per citizen / per idle worker, every tick
              "paid_in": None, "funded_by": "treasury"},    # funded_by: treasury, or mint (new money)
    "taxes": {"income": TAX, "property": TAX, "sales": TAX, "wealth": TAX},
    "treasury": {"start": 0},
    "banks": {"enabled": False, "lender": "treasury",       # lender: treasury (loans come out of it) or bank (new money)
              "interest_percent": 5, "max_loan": 100, "repay_percent": 10},   # repay_percent of the debt is paid back each tick
}
TAXES = ("income", "property", "sales", "wealth")


def merge(base, extra):
    "A deep copy of base with extra laid over it."
    out = copy.deepcopy(base)
    for k, v in extra.items():
        out[k] = merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else copy.deepcopy(v)
    return out


def fill(rules):
    "Put every missing setting in (a mode without an economy block is left alone)."
    if "economy" in rules:
        rules["economy"] = merge(DEFAULTS, rules["economy"])
        rules["economy"]["taxes"] = {k: merge(TAX, rules["economy"]["taxes"].get(k, {})) for k in TAXES}


def on(rules):
    return "economy" in rules


def money(rules):
    return rules["economy"]["money"]


def currency(rules):
    "The resource used as money, or None when the economy is barter only."
    m = money(rules)
    return m["currency"] if m["enabled"] else None


def currency_of(rules):
    "The money resource for wages: the economy's, or plain coin in a mode with no economy block."
    return currency(rules) if on(rules) else "coin"


def wage_buildings(rules):
    if on(rules) and rules["economy"]["labor"]["wage_buildings"] is not None:
        return rules["economy"]["labor"]["wage_buildings"]
    return rules.get("wages", {}).get("buildings", [])


def validate(rules):
    if not on(rules):
        return
    e, res = rules["economy"], set(rules["resources"])
    if e["money"]["currency"] not in res:
        raise ValueError("economy.money.currency must be one of the resources")
    for k in ("inflation_percent", "coin_decay_percent"):
        if not isinstance(e["money"][k], int) or not 0 <= e["money"][k] <= 1000:
            raise ValueError("economy.money.%s must be 0 to 1000" % k)
    if e["land"]["claims"] not in ("price", "free", "closed"):
        raise ValueError("economy.land.claims must be price, free or closed")
    for name, shares in [("default", e["ownership"]["default"])] + list(e["ownership"]["resources"].items()):
        if name != "default" and name not in res:
            raise ValueError("economy.ownership names unknown resource '%s'" % name)
        if set(shares) != {"owner", "treasury", "commons"} or sum(shares.values()) != 100 or min(shares.values()) < 0:
            raise ValueError("economy.ownership '%s': owner, treasury and commons must be whole percents adding to 100" % name)
    for b in wage_buildings(rules):
        if b != "capital" and b not in rules["buildings"]:
            raise ValueError("economy.labor.wage_buildings names unknown building '%s'" % b)
    for name, t in e["taxes"].items():
        if t["in"] is not None and t["in"] not in res:
            raise ValueError("economy.taxes.%s is paid in unknown resource '%s'" % (name, t["in"]))
        if not 0 <= t["rate_percent"] <= 100:
            raise ValueError("economy.taxes.%s.rate_percent must be 0 to 100" % name)
        starts = [b[0] for b in t["brackets"]]
        if starts != sorted(starts) or any(not 0 <= b[1] <= 100 for b in t["brackets"]):
            raise ValueError("economy.taxes.%s.brackets must go up in amount, with rates 0 to 100" % name)
    if e["land"]["proceeds"] not in ("treasury", "nowhere"):
        raise ValueError("economy.land.proceeds must be treasury or nowhere")
    if e["labor"]["funded_by"] not in ("treasury", "mint") or e["banks"]["lender"] not in ("treasury", "bank"):
        raise ValueError("economy.labor.funded_by is treasury or mint; economy.banks.lender is treasury or bank")


# ---------- reading the state ----------

def vault(world):
    "The national treasury: {resource: amount}."
    return world.setdefault("treasury", {})


def level(world):
    "Price level in percent (100 at the start); inflation raises it."
    return world.get("price_level", 100)             # a number, kept exact so 1% a night really compounds


def priced(world, rules, cost, claim=False):
    "A land or building cost after inflation (and, for land, the claim price setting)."
    if not on(rules):
        return cost
    pct = int(level(world) * (rules["economy"]["land"]["price_percent"] if claim else 100) // 100)
    if claim and rules["economy"]["land"]["claims"] == "free":
        return {}
    return {r: -(-v * pct // 100) if v else 0 for r, v in cost.items()}


def land_paid(world, rules, cost):
    "The claim price lands in the treasury when the economy says so."
    if on(rules) and rules["economy"]["land"]["proceeds"] == "treasury":
        for r, v in cost.items():
            vault(world)[r] = vault(world).get(r, 0) + v


def tax_on(base, tax):
    "Tax due on `base`: a flat rate, or marginal brackets [[from, rate %], ...]."
    if base <= 0:
        return 0
    if not tax["brackets"]:
        return base * tax["rate_percent"] // 100
    due = 0
    rows = tax["brackets"]
    for i, (start, rate) in enumerate(rows):
        end = rows[i + 1][0] if i + 1 < len(rows) else base
        due += max(0, min(base, end) - start) * rate // 100
    return due


def tax_res(rules, name):
    return rules["economy"]["taxes"][name]["in"] or currency(rules)


def sales_cut(world, rules, res):
    "Trade tax: take the sales tax out of what is being sent; returns what the buyer receives."
    if not on(rules):
        return res
    tax, r = rules["economy"]["taxes"]["sales"], tax_res(rules, "sales")
    if r is None or r not in res:
        return res
    cut = min(res[r], tax_on(res[r], tax))
    if cut:
        vault(world)[r] = vault(world).get(r, 0) + cut
        world["sales_tax_acc"] = world.get("sales_tax_acc", 0) + cut     # counted in the next night's figures
    return dict(res, **{r: res[r] - cut})


def check_offer(rules, give, get):
    "Trade rules about money: raise ValueError if the offer breaks them."
    if not on(rules):
        return
    m, cur = money(rules), rules["economy"]["money"]["currency"]
    sides = (give.get("resources", {}), get.get("resources", {}))
    if not m["enabled"] and any(cur in s for s in sides):
        raise ValueError("this economy has no money: trade goods for goods")
    cap = m["max_price_per_unit"]
    if cap and m["enabled"]:
        coins = sum(s.get(cur, 0) for s in sides)
        goods = sum(v for s in sides for r, v in s.items() if r != cur)
        if coins and goods and coins > cap * goods:
            raise ValueError("price control: at most %d %s per unit of goods" % (cap, cur))


# ---------- the nightly step ----------

def run(world, rules):
    "Everything economic that happens after the night's work: shares, taxes, loans, benefits, decay, inflation."
    if not on(rules):
        return
    e, cur = rules["economy"], currency(rules)
    world["econ_last"] = last = {"taxes": {"sales": world.pop("sales_tax_acc", 0)}, "benefits": 0, "interest": 0}
    alive = [n for n in world["nations"] if n["alive"]]
    share_out(world, rules, alive)
    pay_taxes(world, rules, alive, last)
    loans(world, rules, last)
    benefits(world, rules, alive, last)
    if cur and e["money"]["coin_decay_percent"]:
        for n in alive:
            n["resources"][cur] -= n["resources"][cur] * e["money"]["coin_decay_percent"] // 100
    if e["money"]["inflation_percent"]:
        world["price_level"] = round(level(world) * (100 + e["money"]["inflation_percent"]) / 100, 4)


def share_out(world, rules, alive):
    "What was made tonight is split: the owner keeps their share, the treasury and the commons (split evenly) get the rest."
    own = rules["economy"]["ownership"]
    for n in alive:
        for r, made in n.get("output", {}).items():
            s = own["resources"].get(r, own["default"])
            if s["owner"] == 100 or made <= 0:
                continue
            to_vault, to_all = made * s["treasury"] // 100, made * s["commons"] // 100
            each = to_all // len(alive)                       # what is left over after an even split stays with the owner
            n["resources"][r] -= to_vault + each * (len(alive) - 1)
            vault(world)[r] = vault(world).get(r, 0) + to_vault
            for m in alive:
                if m is not n:
                    m["resources"][r] += each


def take(world, n, r, amount, last, name):
    "Move up to `amount` of r from a nation into the treasury."
    got = max(0, min(amount, n["resources"].get(r, 0)))
    n["resources"][r] -= got
    vault(world)[r] = vault(world).get(r, 0) + got
    last["taxes"][name] = last["taxes"].get(name, 0) + got
    return got


def pay_taxes(world, rules, alive, last):
    taxes = rules["economy"]["taxes"]
    value = rules["economy"]["land"]["value"]
    for n in alive:
        for name in ("income", "property", "wealth"):
            r = tax_res(rules, name)
            if r is None:
                continue
            base = {"income": n.get("output", {}).get(r, 0),
                    "property": sum(1 for t in world["tiles"].values() if t["owner"] == n["id"]) * value,
                    "wealth": n["resources"].get(r, 0)}[name]
            due = tax_on(base, taxes[name])
            if due:
                got = take(world, n, r, due, last, name)
                from . import world as W
                W.ev(world, n["id"], "Tax: %d %s %s tax%s" % (got, r, name, "" if got == due else " (you could only pay part of %d)" % due))


def benefits(world, rules, alive, last):
    "Basic income for every citizen and unemployment benefit per idle worker, paid from the treasury (or newly made)."
    lab = rules["economy"]["labor"]
    r = lab["paid_in"] or currency(rules)
    if r is None or not (lab["basic_income"] or lab["unemployment_benefit"]):
        return
    owed = {n["id"]: lab["basic_income"] + lab["unemployment_benefit"] * n.get("idle", 0) for n in alive}
    total = sum(owed.values())
    if not total:
        return
    pot = vault(world).get(r, 0)
    pct = 100 if lab["funded_by"] == "mint" else min(100, pot * 100 // total)
    from . import world as W
    paid = 0
    for n in alive:
        got = owed[n["id"]] * pct // 100
        if got:
            n["resources"][r] += got
            paid += got
            W.ev(world, n["id"], "Benefits: you received %d %s" % (got, r))
    if lab["funded_by"] == "treasury":
        vault(world)[r] = pot - paid
    last["benefits"] = paid


def debt(world, nid):
    return world.get("loans", {}).get(str(nid), 0)


def loans(world, rules, last):
    "Interest builds on every debt, then part of it is paid back automatically."
    bank, cur = rules["economy"]["banks"], currency(rules)
    if not world.get("loans") or cur is None:
        return
    for key in list(world["loans"]):
        d = world["loans"][key]
        extra = -(-d * bank["interest_percent"] // 100) if bank["interest_percent"] else 0
        d += extra
        last["interest"] += extra
        n = world["nations"][int(key)]
        pay = min(n["resources"][cur], max(1, d * bank["repay_percent"] // 100) if bank["repay_percent"] else 0, d)
        if pay:
            settle(world, rules, n, pay)
            d -= pay
        if d > 0 and n["alive"]:
            world["loans"][key] = d
        else:
            del world["loans"][key]


def settle(world, rules, n, pay):
    cur = currency(rules)
    n["resources"][cur] -= pay
    if rules["economy"]["banks"]["lender"] == "treasury":
        vault(world)[cur] = vault(world).get(cur, 0) + pay


def borrow(world, rules, nid, amount):
    bank, cur = rules["economy"]["banks"], currency(rules)
    if not bank["enabled"] or cur is None:
        raise ValueError("there are no loans in this economy")
    if not isinstance(amount, int) or amount <= 0:
        raise ValueError("borrow a whole number of %s" % cur)
    if debt(world, nid) + amount > bank["max_loan"]:
        raise ValueError("you can owe at most %d %s (you owe %d)" % (bank["max_loan"], cur, debt(world, nid)))
    if bank["lender"] == "treasury":
        if vault(world).get(cur, 0) < amount:
            raise ValueError("the treasury only has %d %s to lend" % (vault(world).get(cur, 0), cur))
        vault(world)[cur] -= amount
    world["nations"][nid]["resources"][cur] += amount
    world.setdefault("loans", {})[str(nid)] = debt(world, nid) + amount
    return "You borrowed %d %s at %d%% a night. You owe %d." % (amount, cur, bank["interest_percent"], debt(world, nid))


def repay(world, rules, nid, amount):
    cur = currency(rules)
    n = world["nations"][nid]
    if cur is None or not debt(world, nid):
        raise ValueError("you owe nothing")
    pay = min(amount, debt(world, nid), n["resources"][cur])
    if pay <= 0:
        raise ValueError("you have no %s to pay with" % cur)
    settle(world, rules, n, pay)
    left = debt(world, nid) - pay
    if left:
        world["loans"][str(nid)] = left
    else:
        del world["loans"][str(nid)]
    return "You paid back %d %s. You owe %d." % (pay, cur, left)


# ---------- numbers for the dashboard ----------

def wealth(world, rules, n):
    cur = currency(rules) or "food"
    tiles = sum(1 for t in world["tiles"].values() if t["owner"] == n["id"])
    return n["resources"].get(cur, 0) + tiles * rules["economy"]["land"]["value"] - debt(world, n["id"])


def gini(values):
    "0 = everyone has the same, 100 = one person has everything."
    v = sorted(max(0, x) for x in values)
    total = sum(v)
    if len(v) < 2 or not total:
        return 0
    return round(100 * sum((2 * i - len(v) + 1) * x for i, x in enumerate(v)) / (len(v) * total))


def stats(world, rules):
    alive = [n for n in world["nations"] if n["alive"]]
    cur = currency(rules)
    workers = sum(n["workers"] for n in alive)
    last = world.get("econ_last", {"taxes": {}, "benefits": 0, "interest": 0})
    rows = sorted(((wealth(world, rules, n), n["name"]) for n in alive), reverse=True)
    return {"citizens": len(alive),
            "output": sum(sum(n.get("output", {}).values()) for n in alive),
            "money_held": sum(n["resources"].get(cur, 0) for n in alive) if cur else 0,
            "treasury": dict(vault(world)),
            "unemployment_percent": sum(n.get("idle", 0) for n in alive) * 100 // workers if workers else 0,
            "tax_last": dict(last["taxes"]),
            "benefits_last": last["benefits"],
            "debt": sum(world.get("loans", {}).values()),
            "inequality": gini([w for w, _ in rows]),
            "price_level": round(level(world)),
            "richest": rows}
