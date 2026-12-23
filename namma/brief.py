"""A short weekly note for the founder. Figures come from the same books as a question."""

from __future__ import annotations

from datetime import date

from namma.books import load_books
from namma.clock import relative_month
from namma.money import inr

OVERDUE_BEFORE = date(2026, 11, 30)
MONTH = {9: "September", 10: "October", 11: "November"}
AS_OF = date(2026, 11, 30)


def _sum(frame, column: str) -> int:
    if frame is None or frame.empty:
        return 0
    return int(frame[column].sum())


def brief_answer():
    from namma.engine import Table, _filter_sales, _finish

    books = load_books()
    months, _clamped = relative_month("last")
    month = months[0]
    sales = _filter_sales(books, months, [], [])
    by_outlet = []
    for name in sales["outlet"].unique():
        if name in {"Central Kitchen", "Staff Canteen"}:
            continue
        by_outlet.append((name, _sum(sales[sales["outlet"] == name], "net")))
    by_outlet.sort(key=lambda item: item[1], reverse=True)
    best_name, best_net = by_outlet[0] if by_outlet else ("", 0)

    unpaid = books.purchases[books.purchases["balance"] > 0]
    overdue = unpaid[unpaid["due"].map(lambda value: bool(value) and value < OVERDUE_BEFORE)]
    unpaid_total = int(unpaid["balance"].sum())
    overdue_total = int(overdue["balance"].sum())
    overdue_vendors = int(overdue["vendor_id"].nunique())
    bank = books.closing_balance
    left = bank - overdue_total

    dine = _filter_sales(books, [10], [], ["Dine-in"])
    collected = _sum(dine, "cash") + _sum(dine, "upi") + _sum(dine, "card")
    upi = _sum(dine, "upi")
    upi_share = (upi / collected * 100) if collected else 0

    pending = 0
    for row in books.payouts.to_dict("records"):
        if "Pending" in str(row["status"]) or row["status"] == "Not received":
            pending += int(row["expected"]) - int(row["received"])

    headline = (
        f"{MONTH[month]} best outlet was {best_name} at {inr(best_net)}. "
        f"Overdue vendors: {overdue_vendors}, {inr(overdue_total)}. "
        f"Bank on {AS_OF:%d %b}: {inr(bank)}."
    )
    commentary = (
        f"If every overdue bill is paid this week, cash left is {inr(left)}. "
        f"October dine-in collections were {upi_share:.2f}% UPI."
    )
    return _finish(
        "This week's brief",
        headline,
        commentary,
        kpis=[
            ("Unpaid vendors", inr(unpaid_total)),
            ("Overdue", inr(overdue_total)),
            ("Bank", inr(bank)),
            ("Aggregator cash still out", inr(pending)),
        ],
        table=Table(
            caption=f"{MONTH[month]} net sales, top outlets.",
            columns=["Outlet", "Net sales"],
            rows=[[name, inr(amount)] for name, amount in by_outlet[:5]],
        ),
        sources=[
            "Daily sales, net sales, last calendar month.",
            "Purchase invoices, balance due. Overdue means due date before 30 Nov 2026.",
            "Bank statement, closing running balance.",
            "Daily sales, UPI and collected amounts, dine-in, October.",
        ],
        followups=[
            "Which vendors are overdue, and what happens to cash if we pay them all this week?",
            "What is UPI sales percentage for dine-in in October?",
            "Which outlet did best last month?",
        ],
        facts={
            "best_outlet": best_name,
            "best_net": best_net,
            "overdue": overdue_total,
            "bank": bank,
            "left": left,
            "upi_share": round(upi_share, 2),
        },
    )
