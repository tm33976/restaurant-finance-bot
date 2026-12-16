"""Reproduce the Summary sheet from the source tabs."""

from __future__ import annotations

from dataclasses import dataclass

from openpyxl import load_workbook

from namma.books import WORKBOOK, load_books, place_label
from namma.money import paise

AS_OF_OUTSTANDING = "Vendor payables outstanding"
LABELS = {
    "Vendor payables outstanding": "outstanding",
    "Catering receivable": "catering",
    "Aggregator payouts not yet received": "pending",
    "Aggregator short receipts": "short",
    "Bank closing balance": "bank",
}


@dataclass
class Check:
    name: str
    ok: bool
    detail: str


def tieout(books=None) -> list[Check]:
    books = books or load_books()
    checks: list[Check] = []
    summary = _summary()
    checks.append(_sales_block(books, summary["outlets"], "outlet"))
    checks.append(_sales_block(books, summary["channels"], "channel"))
    checks.append(_purchase_block(books, summary["locations"]))
    checks.append(_open_balances(books, summary["open"]))
    checks.append(_bank_rolls(books))
    checks.append(_vendor_payments_tie(books))
    checks.append(_utr_tie(books))
    checks.append(_dates(books))
    checks.append(_restaurant_ids(books))
    return checks


def _sales_block(books, expected: dict, key: str) -> Check:
    bad = []
    for name, months in expected.items():
        if name == "Total":
            continue
        for index, month in enumerate((9, 10, 11), start=1):
            frame = books.sales[books.sales["month"] == month]
            frame = frame[frame[key] == name]
            got = int(frame["net"].sum())
            want = paise(months[index - 1])
            if got != want:
                bad.append(f"{name} m{month}: got {got} want {want}")
        got_total = int(books.sales[books.sales[key] == name]["net"].sum())
        if got_total != paise(months[3]):
            bad.append(f"{name} total")
    return Check(
        f"Net sales by {key}",
        not bad,
        "matches Summary" if not bad else "; ".join(bad[:6]),
    )


def _purchase_block(books, expected: dict) -> Check:
    bad = []
    for label, values in expected.items():
        if label == "Total":
            continue
        canon = {
            "Central Kitchen - Bommasandra": "Central Kitchen",
            "Staff Canteen (CK)": "Staff Canteen",
        }.get(label, label)
        frame = books.purchases[books.purchases["bill_to"] == canon]
        got = (len(frame), int(frame["total"].sum()), int(frame["paid"].sum()), int(frame["balance"].sum()))
        want = (int(values[0]), paise(values[1]), paise(values[2]), paise(values[3]))
        if got != want:
            bad.append(f"{place_label(canon)}: got {got} want {want}")
    return Check("Purchases by location", not bad, "matches Summary" if not bad else "; ".join(bad[:6]))


def _open_balances(books, open_items: dict) -> Check:
    outstanding = int(books.purchases["balance"].sum())
    catering = int(books.catering["balance"].sum())
    payouts = books.payouts
    pending = 0
    short = 0
    for row in payouts.to_dict("records"):
        gap = row["expected"] - row["received"]
        if "Pending" in row["status"] or row["status"] == "Not received":
            pending += gap
        if row["status"] == "Short received":
            short += gap
    got = {
        "outstanding": outstanding,
        "catering": catering,
        "pending": pending,
        "short": short,
        "bank": books.closing_balance,
    }
    bad = []
    for key, value in got.items():
        want = paise(open_items[key])
        if value != want:
            bad.append(f"{key}: got {value} want {want}")
    return Check("Open balances and bank close", not bad, "matches Summary" if not bad else "; ".join(bad))


def _bank_rolls(books) -> Check:
    credits = int(books.bank["cr"].sum())
    debits = int(books.bank["dr"].sum())
    got = books.opening_balance + credits - debits
    ok = got == books.closing_balance
    return Check(
        "Bank opening + in − out = close",
        ok,
        f"{got} vs {books.closing_balance}",
    )


def _vendor_payments_tie(books) -> Check:
    paid = int(books.purchases["paid"].sum())
    bank = int(books.bank.loc[books.bank["category"] == "Vendor payment", "dr"].sum())
    return Check("Vendor payments tie to the bank", paid == bank, f"bills {paid} bank {bank}")


def _utr_tie(books) -> Check:
    rows = [row for row in books.payouts.to_dict("records") if row["utr"] and row["received"]]
    matched = [row for row in rows if row["bank_cr"] == row["received"]]
    ok = len(rows) > 0 and len(matched) == len(rows)
    return Check("Payout UTRs match bank credits", ok, f"{len(matched)} of {len(rows)}")


def _dates(books) -> Check:
    return Check("Text invoice dates parsed", books.text_dates == 40, f"{books.text_dates} text dates")


def _restaurant_ids(books) -> Check:
    unknown = int(books.payouts["outlet"].astype(str).str.startswith("Unknown").sum())
    return Check("Aggregator restaurant IDs join to outlets", unknown == 0, f"{unknown} unknown")


def _summary() -> dict:
    wb = load_workbook(WORKBOOK, data_only=True, read_only=True)
    ws = wb["Summary"]
    rows = [tuple(row) for row in ws.iter_rows(values_only=True)]
    wb.close()
    outlets = _table(rows, "Outlet")
    channels = _table(rows, "Channel")
    locations = _table(rows, "Bill to")
    open_items = {}
    for row in rows:
        if not row:
            continue
        label = row[0] if len(row) else None
        if label in LABELS and len(row) > 1 and row[1] is not None:
            open_items[LABELS[label]] = row[1]
    return {"outlets": outlets, "channels": channels, "locations": locations, "open": open_items}


def _table(rows, header: str) -> dict:
    found = False
    table = {}
    for row in rows:
        if not row:
            if found:
                break
            continue
        label = row[0] if len(row) else None
        if not found:
            if label == header:
                found = True
            continue
        if label in (None, ""):
            break
        table[label] = [row[1], row[2], row[3], row[4] if len(row) > 4 else None]
    return table
