"""Turn a question into slots. Numbers are never decided here."""

from __future__ import annotations

import re
from copy import deepcopy

from namma.clock import relative_month

MONTH_WORDS = (
    (r"\b(september|sept|sep)\b", 9),
    (r"\b(october|oct)\b", 10),
    (r"\b(november|nov)\b", 11),
)

OUTLET_ALIASES = (
    ("electronic city", "Electronic City"),
    ("e-city", "Electronic City"),
    ("ecity", "Electronic City"),
    ("hsr layout", "HSR Layout"),
    ("jp nagar", "JP Nagar"),
    ("j p nagar", "JP Nagar"),
    ("indiranagar", "Indiranagar"),
    ("indira nagar", "Indiranagar"),
    ("malleshwaram", "Malleshwaram"),
    ("malleswaram", "Malleshwaram"),
    ("koramangala", "Koramangala"),
    ("kormangala", "Koramangala"),
    ("jayanagar", "Jayanagar"),
    ("whitefield", "Whitefield"),
    ("central kitchen", "Central Kitchen"),
    ("staff canteen", "Staff Canteen"),
    ("bommasandra", "Central Kitchen"),
    ("hsr", "HSR Layout"),
    ("blr01", "Koramangala"),
    ("blr02", "Indiranagar"),
    ("blr03", "HSR Layout"),
    ("blr04", "Whitefield"),
    ("blr05", "Jayanagar"),
    ("blr06", "JP Nagar"),
    ("blr07", "Malleshwaram"),
    ("blr08", "Electronic City"),
)

CATEGORIES = (
    ("vegetable", "Vegetables & Fruits"),
    ("fruit", "Vegetables & Fruits"),
    ("dairy", "Dairy"),
    ("milk", "Dairy"),
    ("poultry", "Meat & Poultry"),
    ("chicken", "Meat & Poultry"),
    ("mutton", "Meat & Poultry"),
    ("meat", "Meat & Poultry"),
    ("grocery", "Groceries & Staples"),
    ("staple", "Groceries & Staples"),
    ("packaging", "Packaging"),
    ("lpg", "LPG / Fuel"),
    ("fuel", "LPG / Fuel"),
    ("cleaning", "Cleaning & Housekeeping"),
    ("housekeeping", "Cleaning & Housekeeping"),
    ("equipment", "Equipment & Maintenance"),
    ("maintenance", "Equipment & Maintenance"),
    ("beverage", "Beverages"),
    ("bakery", "Bakery"),
)

GENERIC_VENDOR_TOKENS = {
    "pvt", "ltd", "private", "limited", "sons", "traders", "agencies", "enterprises",
    "services", "supplies", "products", "solutions", "works", "company", "and",
    "vendors", "vendor", "invoice", "invoices", "bills", "bill", "paid", "unpaid",
    "overdue", "outstanding", "which", "what", "when", "where", "have", "been",
    "them", "this", "that", "week", "cash", "bank", "from", "with", "much",
    "many", "does", "last", "month", "sales", "still", "owe", "owed", "about",
    "their", "havent", "haven't", "payable", "payables", "purchase", "purchases",
    "outlet", "outlets", "october", "september", "november", "green",
}


def normalize(text: str) -> str:
    text = text.lower().replace("’", "'").replace("‘", "'")
    text = re.sub(r"'s\b", "", text)
    text = re.sub(r"[^a-z0-9%'+.&/-]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def empty_slots() -> dict:
    return {
        "intent": "unknown",
        "months": None,
        "month_label": None,
        "clamped": False,
        "outlets": [],
        "channels": [],
        "aggregators": [],
        "vendor_ids": [],
        "category": None,
        "group": None,
        "rank": None,
        "metric": "net",
        "want_match": False,
        "want_cash": False,
        "explain": False,
        "delivery": False,
        "spend": None,
        "show_paid": False,
        "original": "",
        "inherited": False,
    }


def _months(norm: str) -> tuple[list[int] | None, str | None, bool]:
    if re.search(r"\b(overall|so far|full period|whole period|all three|these three|the quarter)\b", norm):
        return [9, 10, 11], "all", False
    if re.search(r"\blast month\b|\bprevious month\b", norm):
        months, clamped = relative_month("last")
        return months, "last month", clamped
    if re.search(r"\bthis month\b", norm):
        months, clamped = relative_month("this")
        return months, "this month", clamped
    found = []
    for pattern, month in MONTH_WORDS:
        if re.search(pattern, norm) and month not in found:
            found.append(month)
    if found:
        return found, None, False
    return None, None, False


def _outlets(norm: str) -> list[str]:
    found = []
    scratch = f" {norm} "
    for alias, name in sorted(OUTLET_ALIASES, key=lambda item: -len(item[0])):
        pattern = rf"\b{re.escape(alias)}\b"
        if re.search(pattern, scratch):
            if name not in found:
                found.append(name)
            scratch = re.sub(pattern, " ", scratch)
    return found


def _channels(norm: str) -> tuple[list[str], list[str], bool]:
    channels = []
    aggregators = []
    delivery = False
    if "swiggy" in norm:
        aggregators.append("Swiggy")
        channels.append("Swiggy")
    if "zomato" in norm:
        aggregators.append("Zomato")
        channels.append("Zomato")
    if re.search(r"\baggregators?\b", norm) and not aggregators:
        aggregators = ["Swiggy", "Zomato"]
        channels = ["Swiggy", "Zomato"]
    if re.search(r"\bdelivery\b", norm) and not aggregators:
        delivery = True
        channels.extend(["Swiggy", "Zomato"])
    if re.search(r"\bdine[\s-]?in\b|\bdining\b", norm):
        channels.append("Dine-in")
    if re.search(r"\btake[\s-]?away\b|\bparcel\b", norm):
        channels.append("Takeaway")
    if re.search(r"\bcatering\b", norm):
        channels.append("Catering")
    # de-dupe, keep order
    seen = []
    for name in channels:
        if name not in seen:
            seen.append(name)
    return seen, aggregators, delivery


def _group(norm: str) -> str | None:
    if re.search(r"\b(by|per|each) channel\b|\bchannel-wise\b|\bwhich channel\b|\bbest channel\b", norm):
        return "channel"
    if re.search(r"\b(by|per|each) outlet\b|\bevery outlet\b|\boutlet-wise\b|\bwhich outlet\b|\bwhat outlet\b|\bbest outlet\b|\bworst outlet\b", norm):
        return "outlet"
    if "gap" in norm and re.search(r"\b(big|large|highest|most)\b", norm):
        return "outlet"
    return None


def _rank(norm: str) -> str | None:
    if "gap" in norm and re.search(r"\b(big|large|highest|most)\b", norm):
        return "biggest"
    if re.search(r"\bworst\b|\bbottom\b|\blowest\b|\bleast\b", norm):
        return "worst"
    if re.search(r"\bbest\b|\btop\b|\bhighest\b|did best", norm):
        return "best"
    return None


def _metric(norm: str) -> str:
    if "gross" in norm:
        return "gross"
    if re.search(r"\borders\b|\bcovers\b", norm):
        return "orders"
    if re.search(r"\bdiscount", norm):
        return "discount"
    if re.search(r"\bcommission\b", norm):
        return "commission"
    if re.search(r"\bgst\b", norm):
        return "gst"
    if re.search(r"\bbilled\b|\bcollection", norm):
        return "billed"
    return "net"


def _category(norm: str) -> str | None:
    for word, name in CATEGORIES:
        if re.search(rf"\b{word}", norm):
            return name
    return None


def _vendor_ids(norm: str, books) -> list[str]:
    tokens = set(re.findall(r"[a-z]{4,}", norm)) - GENERIC_VENDOR_TOKENS
    if not tokens or books is None:
        return []
    scores: dict[str, int] = {}
    for vendor in books.vendors.to_dict("records"):
        own = set(re.findall(r"[a-z]{4,}", vendor["name"].lower())) - GENERIC_VENDOR_TOKENS
        score = len(tokens & own)
        if score:
            scores[vendor["id"]] = score
    if not scores:
        return []
    best = max(scores.values())
    if best < 1:
        return []
    return [vid for vid, score in scores.items() if score == best]


def _spend(norm: str) -> str | None:
    if re.search(r"\brent\b", norm):
        return "Rent"
    if re.search(r"\bsalar", norm):
        return "Salary"
    if re.search(r"\bpower\b|\belectric|\bbescom\b", norm):
        return "Power"
    if re.search(r"\bgst\b", norm) and re.search(r"\bpaid\b|\bchallan\b", norm):
        return "GST"
    if re.search(r"\bbank charges\b|\bcharges\b", norm):
        return "Bank charges"
    return None


def extract(norm: str, books) -> dict:
    slots = empty_slots()
    months, label, clamped = _months(norm)
    slots["months"] = months
    slots["month_label"] = label
    slots["clamped"] = clamped
    slots["outlets"] = _outlets(norm)
    channels, aggregators, delivery = _channels(norm)
    slots["channels"] = channels
    slots["aggregators"] = aggregators
    slots["delivery"] = delivery
    slots["group"] = _group(norm)
    slots["rank"] = _rank(norm)
    slots["metric"] = _metric(norm)
    slots["category"] = _category(norm)
    slots["spend"] = _spend(norm)
    slots["want_match"] = bool(re.search(r"match|reconcil|gap|compare|versus|\bvs\b|\btie\b|\bsales\b", norm))
    slots["want_cash"] = bool(re.search(r"\bcash\b|bank balance|if we pay|pay them|this week|afford", norm))
    slots["explain"] = bool(re.search(r"^\s*(why|explain|how come)\b", norm))
    slots["show_paid"] = bool(re.search(r"\bpaid\b", norm)) and not bool(
        re.search(r"unpaid|haven't|have not|havent|not paid|owe|outstanding", norm)
    )
    if books is not None and re.search(r"vendor|owe|unpaid|overdue|payable|invoice|bill", norm):
        slots["vendor_ids"] = _vendor_ids(norm, books)
    return slots


def classify(norm: str, slots: dict) -> str:
    vendorish = bool(re.search(r"vendor|haven't paid|have not paid|havent paid|unpaid|\bowe\b|outstanding|payable|not been paid|we owe", norm))
    overdue = "overdue" in norm
    payoutish = bool(slots["aggregators"]) and bool(re.search(r"\bpay|\bpayout|\bpaid|\bsettlement", norm))
    if re.search(r"\bpayout|\bsettlement", norm) or (slots["aggregators"] and re.search(r"\bpaid us\b|\bpay us\b", norm)):
        payoutish = True
    if slots["aggregators"] and re.search(r"\bpay", norm) and not vendorish:
        payoutish = True
    matchish = bool(re.search(r"\bmatch|\breconcil|\bgap|\bcompare|\bversus|\bvs\b", norm))

    if overdue:
        return "overdue_cash"
    if vendorish and not payoutish:
        return "vendor_dues"
    if payoutish or (matchish and slots["aggregators"]):
        return "payout_vs_sales"
    if "petty" in norm:
        return "petty"
    if re.search(r"variance|cash short|upi mismatch|short at closing|cashier|till", norm):
        return "variance"
    if "catering" in norm and re.search(r"receiv|client|owe us|owes us|outstanding|overdue|not paid|who owes|hasn't paid|has not paid", norm):
        return "catering"
    if slots["spend"] and not re.search(r"\bsale|\brevenue", norm):
        return "bank_spend"
    if re.search(r"bank balance|cash in bank|closing balance|money in the bank|how much cash do we have|cash position|bank account", norm):
        return "bank"
    if re.search(r"\bpurchase|\bbought\b|procurement|vendor bill", norm):
        return "purchases"
    if slots["rank"] in {"best", "worst"}:
        return "rank"
    if re.search(r"\bsale|\brevenue|\bturnover|\bbilled\b|\borders\b|\bdiscount|\bcommission\b|\bgst\b|\bhow much\b", norm) or slots["outlets"] or slots["channels"]:
        return "sales"
    return "unknown"


def is_fragment(norm: str, last: dict | None) -> bool:
    if not last:
        return False
    if re.match(r"^(what about|how about|and |same for|same |now |break |split |why\b|explain\b|how come|drill|does it|does that|and does|is that|do they|for )\b", norm):
        return True
    if re.search(r"\b(by|per|each) outlet\b", norm) and "how much" not in norm and "which outlet did" not in norm:
        return True
    if "gap" in norm and re.search(r"\b(big|large|highest|most)\b", norm) and "compare" not in norm:
        return True
    words = norm.split()
    if len(words) <= 4 and not re.search(r"\b(how much|which vendor|which outlet)\b", norm):
        return True
    return False


def _merge(last: dict, new: dict, norm: str) -> dict:
    slots = deepcopy(last)
    slots["inherited"] = True
    slots["explain"] = False
    slots["original"] = norm
    if new["months"]:
        slots["months"] = new["months"]
        slots["month_label"] = new["month_label"]
        slots["clamped"] = new["clamped"]
    if new["outlets"]:
        slots["outlets"] = new["outlets"]
    if new["aggregators"]:
        slots["aggregators"] = new["aggregators"]
        slots["channels"] = [name for name in new["channels"] if name in {"Swiggy", "Zomato"}] or new["aggregators"][:]
    elif new["channels"]:
        slots["channels"] = new["channels"]
    if new["group"]:
        slots["group"] = new["group"]
    if new["rank"]:
        slots["rank"] = new["rank"]
    if new["metric"] != "net":
        slots["metric"] = new["metric"]
    if new["vendor_ids"]:
        slots["vendor_ids"] = new["vendor_ids"]
    if new["category"]:
        slots["category"] = new["category"]
    if new["spend"]:
        slots["spend"] = new["spend"]
    if re.search(r"match|reconcil|gap|compare|\bsales\b", norm):
        slots["want_match"] = True
    if new["want_cash"]:
        slots["want_cash"] = True
    if re.search(r"\bwhy\b|^explain\b|how come", norm):
        slots["explain"] = True
        slots["want_match"] = True
    if re.search(r"\b(by|per|each) outlet\b|\bevery outlet\b", norm) or slots["rank"] == "biggest":
        slots["group"] = "outlet"
    return slots


def parse(text: str, last: dict | None, books) -> dict:
    norm = normalize(text)
    extracted = extract(norm, books)
    if is_fragment(norm, last):
        slots = _merge(last, extracted, norm)
    else:
        slots = extracted
        slots["intent"] = classify(norm, slots)
        if slots["intent"] == "rank" and not slots["group"]:
            slots["group"] = "channel" if "channel" in norm else "outlet"
        if slots["intent"] == "rank" and not slots["months"]:
            months, clamped = relative_month("last")
            slots["months"] = months
            slots["month_label"] = "last month"
            slots["clamped"] = clamped
        if slots["intent"] == "payout_vs_sales" and (slots["group"] == "outlet" or slots["rank"] == "biggest"):
            slots["want_match"] = True
    slots["original"] = text
    return slots
