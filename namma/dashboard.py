"""Founder dashboard figures. Same books as a typed question."""

from __future__ import annotations

from namma.books import load_books
from namma.engine import CHANNELS, MONTH
from namma.money import inr


def _sum(frame, column: str) -> int:
    if frame is None or frame.empty:
        return 0
    return int(frame[column].sum())


def dashboard() -> dict:
    books = load_books()
    revenue = _sum(books.sales, "net")
    collected = _sum(books.sales, "cash") + _sum(books.sales, "upi") + _sum(books.sales, "card")
    dues = int(books.purchases["balance"].sum())
    months = []
    for month in (9, 10, 11):
        frame = books.sales[books.sales["month"] == month]
        months.append(
            {
                "label": MONTH[month],
                "value": _sum(frame, "net"),
                "display": inr(_sum(frame, "net")),
            }
        )
    channels = []
    for channel in CHANNELS:
        amount = _sum(books.sales[books.sales["channel"] == channel], "net")
        channels.append({"label": channel, "value": amount, "display": inr(amount)})
    return {
        "kpis": [
            {"label": "Total revenue", "value": inr(revenue), "hint": "Net sales, Sep–Nov"},
            {"label": "Net collection", "value": inr(collected), "hint": "Cash, UPI and card received"},
            {"label": "Pending dues", "value": inr(dues), "hint": "Vendor bills still open"},
        ],
        "months": months,
        "channels": channels,
    }
