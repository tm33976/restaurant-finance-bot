"""Rupee formatting. Amounts inside the app are integer paise."""

from decimal import Decimal, ROUND_HALF_UP


def paise(value) -> int:
    if value is None or value == "":
        return 0
    if isinstance(value, str):
        value = value.replace(",", "").replace("₹", "").replace("Rs", "").strip()
        if not value:
            return 0
    return int((Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)) * 100)


def rupees(amount) -> float:
    return int(amount) / 100


def _group(whole: str) -> str:
    if len(whole) <= 3:
        return whole
    head, tail = whole[:-3], whole[-3:]
    parts = []
    while len(head) > 2:
        parts.append(head[-2:])
        head = head[:-2]
    if head:
        parts.append(head)
    return ",".join(reversed(parts)) + "," + tail


def inr(amount) -> str:
    amount = int(amount)
    sign = "-" if amount < 0 else ""
    rupee, paisa = divmod(abs(amount), 100)
    grouped = _group(str(rupee))
    if paisa == 0:
        return f"{sign}₹{grouped}"
    return f"{sign}₹{grouped}.{paisa:02d}"
