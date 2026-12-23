"""Bar-chart images for Telegram. Same figures as the website charts."""

from __future__ import annotations

import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from namma.dashboard import dashboard
from namma.engine import Answer, _paise_from_inr
from namma.money import inr

EXPORTS = Path("exports") / "charts"
PAPER = "#f4efe4"
CARD = "#fffaf3"
INK = "#1c1915"
GREEN = "#1e5c45"
TRACK = "#d7c7ae"
MUTED = "#6d6458"
LINE = "#e3d7c4"


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\calibri.ttf",
        r"C:\Windows\Fonts\arial.ttf",
    ):
        if os.path.exists(candidate):
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()


def _amount(cell) -> int | None:
    text = str(cell).split("·")[0]
    parsed = _paise_from_inr(text)
    if parsed is not None:
        return abs(parsed)
    raw = text.replace("₹", "").replace(",", "").replace("%", "").strip()
    try:
        return abs(int(round(float(raw) * 100)))
    except ValueError:
        return None


def _money_index(table, headline: str) -> int | None:
    columns = [name.lower() for name in table.columns]
    rupee = [
        index
        for index, name in enumerate(columns)
        if index > 0 and any("₹" in str(row[index]) for row in table.rows)
    ]
    text = f"{table.caption} {headline}".lower()
    prefer = []
    if "overdue" in text:
        prefer.append("overdue")
    if any(word in text for word in ("owe", "outstanding", "unpaid")):
        prefer.extend(["outstanding", "balance due"])
    if "gap" in text:
        prefer.append("gap")
    prefer.extend(
        ["balance due", "gap", "amount", "net difference", "cash received", "net sales", "invoice total", "outstanding", "overdue", "paid"]
    )
    for name in prefer:
        if name in columns and columns.index(name) in rupee:
            return columns.index(name)
    if rupee:
        return rupee[0]
    for index in range(1, len(table.columns)):
        if any(_amount(row[index]) is not None for row in table.rows):
            return index
    return None


def answer_rows(result: Answer, choice_id: str | None = None) -> tuple[str, list[dict]]:
    if result.decision and result.decision.get("choices"):
        choices = result.decision["choices"]
        choice = next((item for item in choices if item["id"] == choice_id), choices[0])
        return choice["label"], list(choice.get("bars") or [])
    if result.table and result.table.rows:
        index = _money_index(result.table, result.headline)
        if index:
            rows = []
            for row in result.table.rows[:8]:
                value = _amount(row[index])
                if value is None:
                    continue
                rows.append({"label": str(row[0]), "value": value, "display": str(row[index])})
            if rows:
                return result.table.caption or "Breakdown", rows
    rows = []
    for item in result.kpis:
        label, display = item if isinstance(item, tuple) else (item.get("label"), item.get("value"))
        value = _amount(display)
        if value is None:
            continue
        rows.append({"label": str(label), "value": value, "display": str(display)})
    return "Key figures", rows


def _draw_bars(draw: ImageDraw.ImageDraw, rows: list[dict], top: int, width: int, font, small) -> int:
    usable = [row for row in rows if row.get("value")]
    peak = max((row["value"] for row in usable), default=1)
    y = top
    label_w = 250
    amount_w = 160
    bar_x = 36 + label_w
    bar_w = width - bar_x - amount_w - 36
    for row in usable:
        label = str(row["label"])
        if len(label) > 28:
            label = label[:27] + "…"
        draw.text((36, y), label, fill=INK, font=small)
        draw.text((width - 36, y), str(row.get("display") or inr(row["value"])), fill=MUTED, font=small, anchor="ra")
        track_y = y + 28
        draw.rounded_rectangle((bar_x, track_y, bar_x + bar_w, track_y + 14), radius=7, fill=TRACK)
        fill = max(8, int(bar_w * row["value"] / peak))
        draw.rounded_rectangle((bar_x, track_y, bar_x + fill, track_y + 14), radius=7, fill=GREEN)
        y += 58
    return y


def render_bars(title: str, rows: list[dict], path: Path) -> Path | None:
    usable = [row for row in rows if row.get("value")]
    if not usable:
        return None
    width = 920
    height = 88 + len(usable) * 58 + 24
    image = Image.new("RGB", (width, height), PAPER)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((16, 16, width - 16, height - 16), radius=22, fill=CARD, outline=LINE)
    draw.text((36, 32), title, fill=INK, font=_font(28))
    _draw_bars(draw, usable, 84, width, _font(28), _font(20))
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, "PNG")
    return path


def answer_chart(result: Answer, choice_id: str | None = None) -> Path | None:
    title, rows = answer_rows(result, choice_id)
    if not rows:
        return None
    suffix = choice_id or "answer"
    return render_bars(title, rows, EXPORTS / f"{result.id or 'answer'}-{suffix}.png")


def dashboard_chart() -> Path:
    data = dashboard()
    width = 920
    month_rows = data["months"]
    channel_rows = data["channels"]
    height = 250 + len(month_rows) * 58 + 70 + len(channel_rows) * 58
    image = Image.new("RGB", (width, height), PAPER)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((16, 16, width - 16, height - 16), radius=22, fill=CARD, outline=LINE)
    title_font = _font(28)
    small = _font(18)
    draw.text((36, 32), "Namma Oota", fill=INK, font=title_font)
    box_w = 270
    for index, kpi in enumerate(data["kpis"]):
        x = 36 + index * (box_w + 16)
        draw.rounded_rectangle((x, 78, x + box_w, 168), radius=16, fill="#f7f1e6")
        draw.text((x + 14, 90), kpi["label"], fill=MUTED, font=small)
        draw.text((x + 14, 116), kpi["value"], fill=INK, font=_font(24))
    y = 196
    draw.text((36, y), "Monthly revenue", fill=INK, font=_font(22))
    y = _draw_bars(draw, month_rows, y + 36, width, title_font, _font(20))
    draw.text((36, y + 8), "Sales by channel", fill=INK, font=_font(22))
    _draw_bars(draw, channel_rows, y + 44, width, title_font, _font(20))
    path = EXPORTS / "dashboard.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, "PNG")
    return path
