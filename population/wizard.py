"""The setup wizard's fields: what the person founding a Democracy country can set before the game starts.
A draft is {"preset": rules file name, "set": {field key: value}}; build_rules() turns it into a checked ruleset.
No Discord code here."""
import os

from . import economy, ruleset

RULES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rules")
STEPS = [("preset", "Start from"), ("money", "Money and land"), ("taxes", "Taxes and benefits"), ("country", "The country")]
CLAIMS = ["price", "free", "closed"]
PROCEEDS = ["treasury", "nowhere"]
FUNDED = ["treasury", "mint"]
LENDER = ["treasury", "bank"]


def field(key, step, label, kind, path, limits=None, note=""):
    return {"key": key, "step": step, "label": label, "kind": kind, "path": path, "limits": limits, "note": note}


TAX_NOTE = " Setting a flat rate replaces the preset's brackets."
FIELDS = [
    field("money_on", "money", "Use money (off means barter)", "switch", ("economy", "money", "enabled"),
          note="Off: nobody may offer or ask for coins. Taxes and benefits should then be paid in goods."),
    field("inflation", "money", "Inflation (% a night)", "number", ("economy", "money", "inflation_percent"), (0, 50), "Land and building prices rise by this much every night."),
    field("decay", "money", "Coin decay (% a night)", "number", ("economy", "money", "coin_decay_percent"), (0, 50), "Savings lose this much every night."),
    field("price_cap", "money", "Price cap (coins per unit)", "number", ("economy", "money", "max_price_per_unit"), (0, 100), "The most a trade may ask per unit of goods. 0 means no limit."),
    field("claims", "money", "Claiming land", "choice", ("economy", "land", "claims"), CLAIMS, "price: pay the claim price. free: no cost. closed: players cannot claim."),
    field("claim_price", "money", "Land price (% of normal)", "number", ("economy", "land", "price_percent"), (0, 500)),
    field("proceeds", "money", "Claim prices go to", "choice", ("economy", "land", "proceeds"), PROCEEDS, "The national treasury, or nowhere (they are simply spent)."),
    field("state_share", "money", "State share of everything made (%)", "number", ("economy", "ownership", "default", "treasury"), (0, 100),
          "This share of what is produced goes to the national treasury."),
    field("commons_share", "money", "Shared share of everything made (%)", "number", ("economy", "ownership", "default", "commons"), (0, 100),
          "This share is split evenly between all citizens. The rest stays with whoever made it."),
    field("income_tax", "taxes", "Income tax (%)", "number", ("economy", "taxes", "income", "rate_percent"), (0, 100), "Of each night's income." + TAX_NOTE),
    field("property_tax", "taxes", "Property tax (%)", "number", ("economy", "taxes", "property", "rate_percent"), (0, 100), "Of the value of your land, every night." + TAX_NOTE),
    field("sales_tax", "taxes", "Sales tax (%)", "number", ("economy", "taxes", "sales", "rate_percent"), (0, 100), "Of what a seller receives in a trade." + TAX_NOTE),
    field("wealth_tax", "taxes", "Wealth tax (%)", "number", ("economy", "taxes", "wealth", "rate_percent"), (0, 100), "Of what you hold, every night." + TAX_NOTE),
    field("basic_income", "taxes", "Basic income (per citizen a night)", "number", ("economy", "labor", "basic_income"), (0, 1000)),
    field("unemployment", "taxes", "Unemployment benefit (per idle worker)", "number", ("economy", "labor", "unemployment_benefit"), (0, 1000)),
    field("funded_by", "taxes", "Benefits are paid from", "choice", ("economy", "labor", "funded_by"), FUNDED, "The treasury (shared out if it runs short), or newly made money."),
    field("banks", "taxes", "Banks and loans", "switch", ("economy", "banks", "enabled"), note="Citizens can borrow with /loan and pay back with /repay."),
    field("interest", "taxes", "Loan interest (% a night)", "number", ("economy", "banks", "interest_percent"), (0, 100)),
    field("max_loan", "taxes", "Most one citizen can owe", "number", ("economy", "banks", "max_loan"), (0, 10000)),
    field("lender", "taxes", "Loans come from", "choice", ("economy", "banks", "lender"), LENDER, "The treasury lends what it holds; a bank makes new money."),
    field("repay", "taxes", "Paid back automatically (% of debt a night)", "number", ("economy", "banks", "repay_percent"), (0, 100)),
    field("country_name", "country", "Country name", "text", ("country", "name"), (2, 30)),
    field("public_land", "country", "Public land (% of free land)", "number", ("public_land_percent",), (0, 60), "Land nobody can claim."),
    field("radius", "country", "Map size (radius, 0 = sized for the players)", "number", None, (0, 20), "A radius of 5 is about 90 tiles."),
]
BY_KEY = {f["key"]: f for f in FIELDS}
TAX_KEYS = {"income_tax": "income", "property_tax": "property", "sales_tax": "sales", "wealth_tax": "wealth"}


def presets():
    "The modes that have an economy: [(file name, ruleset)]."
    out = []
    for f in sorted(os.listdir(RULES_DIR)):
        if f.endswith(".json"):
            rules = ruleset.load(os.path.join(RULES_DIR, f))
            if economy.on(rules):
                out.append((f[:-5], rules))
    return out


def dig(node, path):
    for step in path:
        node = node[step]
    return node


def put(node, path, value):
    for step in path[:-1]:
        node = node[step]
    node[path[-1]] = value


def clean(key, value):
    "The value as the right type, or ValueError saying what is allowed."
    f = BY_KEY.get(key)
    if f is None:
        raise ValueError("there is no setting '%s'" % key)
    if f["kind"] == "switch":
        return bool(value)
    if f["kind"] == "choice":
        if value not in f["limits"]:
            raise ValueError("%s must be one of: %s" % (f["label"], ", ".join(f["limits"])))
        return value
    if f["kind"] == "text":
        value = str(value).strip()
        if not f["limits"][0] <= len(value) <= f["limits"][1]:
            raise ValueError("%s must be %d to %d letters" % (f["label"], *f["limits"]))
        return value
    lo, hi = f["limits"]
    if isinstance(value, bool) or not isinstance(value, int) or not lo <= value <= hi:
        raise ValueError("%s must be a whole number from %d to %d" % (f["label"], lo, hi))
    return value


def build_rules(preset, chosen):
    "The preset's ruleset with the chosen settings laid over it, checked. Returns (rules, radius or None)."
    path = os.path.join(RULES_DIR, preset + ".json")
    if not os.path.exists(path) or preset not in [p for p, _ in presets()]:
        raise ValueError("unknown preset '%s'" % preset)
    rules = ruleset.load(path)
    radius = None
    for key, value in chosen.items():
        value = clean(key, value)
        if key == "radius":
            radius = value or None
            continue
        put(rules, BY_KEY[key]["path"], value)
        if key in TAX_KEYS:
            rules["economy"]["taxes"][TAX_KEYS[key]]["brackets"] = []
        if key in ("state_share", "commons_share"):
            shares = rules["economy"]["ownership"]["default"]
            if shares["treasury"] + shares["commons"] > 100:
                raise ValueError("the state share and the shared share cannot add up to more than 100")
            shares["owner"] = 100 - shares["treasury"] - shares["commons"]
    ruleset.check(rules)
    return rules, radius


def values(rules, radius):
    "{field key: current value} for showing in the wizard."
    out = {f["key"]: dig(rules, f["path"]) for f in FIELDS if f["path"]}
    out["radius"] = radius or 0
    return out
