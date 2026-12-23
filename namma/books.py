"""Load the Namma Oota workbook and standardise the messy bits.

Money is stored as integer paise. Outlet spellings, vendor bill names and
mixed invoice dates are cleaned here. Every later total is a filter and a sum
of these cells.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

from namma.money import paise

ROOT = Path(__file__).resolve().parent.parent
WORKBOOK = ROOT / "data" / "namma_oota.xlsx"

OUTLETS = [
    "Koramangala",
    "Indiranagar",
    "HSR Layout",
    "Whitefield",
    "Jayanagar",
    "JP Nagar",
    "Malleshwaram",
    "Electronic City",
]
PLACES = OUTLETS + ["Central Kitchen", "Staff Canteen"]

# Longer aliases are applied first by the parser. This map is for cell values.
# Labels the workbook uses on purpose. Not spelling mistakes.
SILENT_LABELS = {
    "central kitchen - bommasandra",
    "staff canteen (ck)",
    "central kitchen",
    "staff canteen",
    "ck",
}

CELL_ALIASES = {
    "koramangala": "Koramangala",
    "kormangala": "Koramangala",
    "indiranagar": "Indiranagar",
    "indira nagar": "Indiranagar",
    "hsr layout": "HSR Layout",
    "hsr": "HSR Layout",
    "whitefield": "Whitefield",
    "jayanagar": "Jayanagar",
    "jp nagar": "JP Nagar",
    "j p nagar": "JP Nagar",
    "malleshwaram": "Malleshwaram",
    "malleswaram": "Malleshwaram",
    "electronic city": "Electronic City",
    "central kitchen": "Central Kitchen",
    "central kitchen - bommasandra": "Central Kitchen",
    "ck": "Central Kitchen",
    "staff canteen": "Staff Canteen",
    "staff canteen (ck)": "Staff Canteen",
}

DISPLAY = {
    "Central Kitchen": "Central Kitchen - Bommasandra",
    "Staff Canteen": "Staff Canteen (CK)",
}

UTR_RE = re.compile(r"\b([A-Z]{4}\d{8,})\b")


def place_label(name: str) -> str:
    return DISPLAY.get(name, name)


def parse_date(value):
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    for fmt in ("%d-%m-%Y", "%d/%m/%y", "%d/%m/%Y", "%d %b %Y", "%d %B %Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Unrecognised date {value!r}")


def clean_id(value) -> str:
    if value is None or value == "":
        return ""
    if isinstance(value, float):
        return str(int(value))
    if isinstance(value, int):
        return str(value)
    return str(value).strip()


def _rows(ws):
    data = ws.iter_rows(values_only=True)
    header = next(data)
    for row in data:
        if row is None or all(cell is None or cell == "" for cell in row):
            continue
        yield header, row


@dataclass
class Books:
    sales: pd.DataFrame
    payouts: pd.DataFrame
    purchases: pd.DataFrame
    vendors: pd.DataFrame
    catering: pd.DataFrame
    petty: pd.DataFrame
    variance: pd.DataFrame
    bank: pd.DataFrame
    outlets: pd.DataFrame
    fixes: Counter = field(default_factory=Counter)
    text_dates: int = 0
    blank_shortfall: int = 0
    opening_balance: int = 0
    closing_balance: int = 0
    closing_date: date | None = None

    @classmethod
    def load(cls, path: Path = WORKBOOK) -> "Books":
        wb = load_workbook(path, data_only=True, read_only=True)
        books = cls.__new__(cls)
        books.fixes = Counter()
        books.text_dates = 0
        books.blank_shortfall = 0
        code_map, id_maps, outlets = _outlets(wb["Outlets"])
        books.outlets = pd.DataFrame(outlets)
        books.sales = pd.DataFrame(_sales(wb["Daily sales"], code_map, books))
        books.vendors = pd.DataFrame(_vendors(wb["Vendors"]))
        vendor_names = dict(zip(books.vendors["id"], books.vendors["name"]))
        books.purchases = pd.DataFrame(_purchases(wb["Purchase invoices"], vendor_names, code_map, books))
        books.payouts = pd.DataFrame(_payouts(wb["Aggregator payouts"], id_maps, books))
        books.catering = pd.DataFrame(_catering(wb["Catering invoices"]))
        books.petty = pd.DataFrame(_petty(wb["Petty cash"], code_map, books))
        books.variance = pd.DataFrame(_variance(wb["Cash-UPI variance"], books))
        books.bank = pd.DataFrame(_bank(wb["Bank statement"], code_map, books))
        _attach_bank_credits(books)
        wb.close()
        return books

    def quality_notes(self, kinds: set[str]) -> list[str]:
        notes = []
        if "outlet" in kinds:
            bits = [
                f"{raw} → {canon} ({n} rows)"
                for (kind, raw, canon), n in sorted(self.fixes.items())
                if kind == "outlet"
            ]
            if bits:
                notes.append("Outlet names were standardised before summing: " + "; ".join(bits) + ".")
        if "vendor" in kinds:
            count = sum(n for (kind, _, _), n in self.fixes.items() if kind == "vendor")
            if count:
                notes.append(
                    f"{count} purchase bills spell the vendor differently from the vendor master "
                    "(Shri/Sri, Laxmi/Lakshmi, shortened names, ALL CAPS). They were matched on vendor ID, not on the text."
                )
        if "date" in kinds and self.text_dates:
            notes.append(
                f"{self.text_dates} purchase-invoice dates were text rather than real dates "
                "(01-09-2026, 02/09/26, 04 Sep 2026). They were parsed before any total."
            )
        if "payout" in kinds and self.blank_shortfall:
            notes.append(
                f"{self.blank_shortfall} aggregator rows marked 'Not received' leave Difference blank or zero. "
                "The missing money is payout expected minus amount received."
            )
        return notes


def _canon_place(value, code_map, books: Books) -> str:
    if value is None or value == "":
        return ""
    raw = str(value).strip()
    upper = raw.upper()
    if upper in code_map:
        name = code_map[upper]
        if raw.lower() != name.lower():
            books.fixes[("outlet", raw, name)] += 1
        return name
    key = raw.lower()
    if key in CELL_ALIASES:
        name = CELL_ALIASES[key]
        if raw != name and key not in SILENT_LABELS:
            books.fixes[("outlet", raw, name)] += 1
        return name
    return raw


def _outlets(ws):
    code_map = {}
    swiggy = {}
    zomato = {}
    rows = []
    for header, row in _rows(ws):
        code = clean_id(row[0])
        name = str(row[1]).strip() if row[1] else ""
        if not code:
            continue
        if name == "Central Kitchen":
            canon = "Central Kitchen"
        else:
            canon = CELL_ALIASES.get(name.lower(), name)
        code_map[code.upper()] = canon
        sid = clean_id(row[5]) if len(row) > 5 else ""
        zid = clean_id(row[6]) if len(row) > 6 else ""
        if sid:
            swiggy[sid] = canon
        if zid:
            zomato[zid] = canon
        rows.append(
            {
                "code": code.upper(),
                "name": canon,
                "swiggy_id": sid,
                "zomato_id": zid,
                "upi_mid": clean_id(row[7]) if len(row) > 7 else "",
                "card_mid": clean_id(row[8]) if len(row) > 8 else "",
                "manager": row[9] if len(row) > 9 else "",
            }
        )
    return code_map, {"Swiggy": swiggy, "Zomato": zomato}, rows


def _sales(ws, code_map, books: Books):
    rows = []
    for _, row in _rows(ws):
        if row[0] is None:
            continue
        when = parse_date(row[0])
        rows.append(
            {
                "date": when,
                "month": when.month,
                "outlet": _canon_place(row[4] or row[3], code_map, books),
                "channel": str(row[5]).strip(),
                "orders": int(row[6] or 0),
                "gross": paise(row[7]),
                "discount": paise(row[8]),
                "loyalty": paise(row[9]),
                "net": paise(row[10]),
                "gst": paise(row[11]),
                "billed": paise(row[12]),
                "cash": paise(row[13]),
                "upi": paise(row[14]),
                "card": paise(row[15]),
                "collected": paise(row[16]),
                "commission": paise(row[17]),
                "gst_comm": paise(row[18]),
                "penalty": paise(row[19]),
            }
        )
    return rows


def _vendors(ws):
    rows = []
    for _, row in _rows(ws):
        if not row[0]:
            continue
        rows.append(
            {
                "id": str(row[0]).strip(),
                "name": str(row[1]).strip(),
                "category": str(row[2] or "").strip(),
                "status": str(row[3] or "").strip(),
                "credit_days": int(row[6] or 0),
            }
        )
    return rows


def _purchases(ws, vendor_names, code_map, books: Books):
    rows = []
    for _, row in _rows(ws):
        if not row[0]:
            continue
        if isinstance(row[1], str):
            books.text_dates += 1
        vid = str(row[2]).strip()
        bill_name = str(row[3] or "").strip()
        master = vendor_names.get(vid, bill_name)
        if bill_name and master and bill_name.lower() != master.lower():
            books.fixes[("vendor", bill_name, master)] += 1
        rows.append(
            {
                "invoice": str(row[0]).strip(),
                "date": parse_date(row[1]),
                "vendor_id": vid,
                "bill_name": bill_name,
                "vendor": master,
                "bill_to": _canon_place(row[5], code_map, books),
                "category": str(row[6] or "").strip(),
                "description": str(row[7] or "").strip(),
                "total": paise(row[13]),
                "due": parse_date(row[14]),
                "paid": paise(row[15]),
                "balance": paise(row[16]),
                "status": str(row[17] or "").strip(),
            }
        )
    return rows


def _payouts(ws, id_maps, books: Books):
    rows = []
    for _, row in _rows(ws):
        if not row[0]:
            continue
        aggregator = str(row[1]).strip()
        rid = clean_id(row[2])
        outlet = id_maps.get(aggregator, {}).get(rid, "")
        if not outlet:
            books.fixes[("restaurant_id", rid, aggregator)] += 1
            outlet = f"Unknown {rid}"
        status = str(row[17] or "").strip()
        expected = paise(row[12])
        received = paise(row[14])
        difference = paise(row[16])
        if status == "Not received" and difference == 0 and expected != received:
            books.blank_shortfall += 1
        rows.append(
            {
                "id": str(row[0]).strip(),
                "aggregator": aggregator,
                "restaurant_id": rid,
                "outlet": outlet,
                "period_from": parse_date(row[3]),
                "period_to": parse_date(row[4]),
                "orders": int(row[5] or 0),
                "net_value": paise(row[6]),
                "commission": paise(row[7]),
                "gst_comm": paise(row[8]),
                "penalty": paise(row[9]),
                "ads": paise(row[10]),
                "tds": paise(row[11]),
                "expected": expected,
                "payout_date": parse_date(row[13]),
                "received": received,
                "utr": str(row[15]).strip() if row[15] else "",
                "difference": difference,
                "status": status,
                "remarks": str(row[18] or "").strip() if len(row) > 18 and row[18] else "",
            }
        )
    return rows


def _catering(ws):
    rows = []
    for _, row in _rows(ws):
        if not row[0]:
            continue
        rows.append(
            {
                "invoice": str(row[0]).strip(),
                "date": parse_date(row[1]),
                "client": str(row[3]).strip(),
                "outlet": str(row[4]).strip(),
                "total": paise(row[11]),
                "due": parse_date(row[13]),
                "received": paise(row[14]),
                "balance": paise(row[16]),
                "status": str(row[17] or "").strip(),
            }
        )
    return rows


def _petty(ws, code_map, books: Books):
    rows = []
    for _, row in _rows(ws):
        if row[0] is None:
            continue
        rows.append(
            {
                "date": parse_date(row[0]),
                "month": parse_date(row[0]).month,
                "outlet": _canon_place(row[1], code_map, books),
                "item": str(row[2] or "").strip(),
                "paid_to": str(row[3] or "").strip(),
                "amount": paise(row[4]),
                "bill": str(row[5] or "").strip(),
                "cashier": str(row[6] or "").strip(),
            }
        )
    return rows


def _variance(ws, books: Books):
    rows = []
    for _, row in _rows(ws):
        if row[0] is None:
            continue
        when = parse_date(row[0])
        rows.append(
            {
                "date": when,
                "month": when.month,
                "outlet": _canon_place(row[1], {}, books),
                "cashier": str(row[2] or "").strip(),
                "cash_pos": paise(row[3]),
                "upi_pos": paise(row[4]),
                "cash_counted": paise(row[5]),
                "upi_report": paise(row[6]),
                "cash_diff": paise(row[7]),
                "upi_diff": paise(row[8]),
                "net_diff": paise(row[9]),
                "remarks": str(row[10] or "").strip() if len(row) > 10 and row[10] else "",
            }
        )
    return rows


def _bank_category(narration: str) -> str:
    text = narration.upper()
    if text.startswith("OPENING"):
        return "Opening"
    if "SALARY" in text:
        return "Salary"
    if text.startswith("UPI SETTLEMENT"):
        return "UPI settlement"
    if text.startswith("MERCHANT SETTL"):
        return "Card settlement"
    if "CASH DEP" in text:
        return "Cash deposit"
    if "GST" in text:
        return "GST"
    if "RENT" in text:
        return "Rent"
    if "BESCOM" in text or "POWER" in text:
        return "Power"
    if "CHGS" in text or "CHARGE" in text:
        return "Bank charges"
    if text.startswith(("NEFT CR", "IMPS CR", "RTGS CR")):
        if "SWIGGY" in text:
            return "Swiggy payout"
        if "ZOMATO" in text:
            return "Zomato payout"
        return "Customer receipt"
    if text.startswith(("NEFT DR", "IMPS DR", "RTGS DR")):
        return "Vendor payment"
    return "Other"


def _bank_outlet(narration: str, code_map) -> str:
    text = narration.upper()
    for code, name in code_map.items():
        if code in text:
            return name
    if "ELECTRONIC" in text:
        return "Electronic City"
    for alias, name in sorted(CELL_ALIASES.items(), key=lambda item: -len(item[0])):
        if name not in OUTLETS and name != "Central Kitchen":
            continue
        if re.search(rf"\b{re.escape(alias.upper())}\b", text):
            return name
    return ""


def _bank(ws, code_map, books: Books):
    rows = []
    for _, row in _rows(ws):
        if row[2] is None and row[6] is None:
            continue
        narration = str(row[2] or "").strip()
        when = parse_date(row[0]) if row[0] else None
        balance = paise(row[6])
        category = _bank_category(narration)
        utr = ""
        match = UTR_RE.search(narration.upper())
        if match:
            utr = match.group(1)
        rows.append(
            {
                "date": when,
                "narration": narration,
                "ref": str(row[3] or "").strip() if row[3] else "",
                "dr": paise(row[4]),
                "cr": paise(row[5]),
                "balance": balance,
                "category": category,
                "outlet": _bank_outlet(narration, code_map),
                "utr": utr,
            }
        )
    if rows:
        books.opening_balance = rows[0]["balance"]
        books.closing_balance = rows[-1]["balance"]
        books.closing_date = rows[-1]["date"]
    return rows


def _attach_bank_credits(books: Books):
    by_utr = {}
    for record in books.bank.to_dict("records"):
        if record["utr"]:
            by_utr[record["utr"]] = record
    credits = []
    dates = []
    for utr, received in zip(books.payouts["utr"], books.payouts["received"]):
        hit = by_utr.get(utr) if utr else None
        if hit is None:
            credits.append(0)
            dates.append(None)
        else:
            credits.append(int(hit["cr"]))
            dates.append(hit["date"])
    books.payouts["bank_cr"] = credits
    books.payouts["bank_date"] = dates


_CACHE: Books | None = None


def load_books(force: bool = False) -> Books:
    """Read Supabase when DATABASE_URL is set. The workbook is the import source."""
    global _CACHE
    if _CACHE is None or force:
        from namma.env import load_env

        load_env()
        books = None
        try:
            from namma.db import database_url, ensure_loaded, load_from_db

            if database_url():
                books = load_from_db()
                if books is None:
                    books = Books.load()
                    ensure_loaded(books)
                    books = load_from_db() or books
        except Exception as exc:
            print(f"supabase load failed: {type(exc).__name__}", flush=True)
            books = None
        if books is None:
            books = Books.load()
        _CACHE = books
    return _CACHE
