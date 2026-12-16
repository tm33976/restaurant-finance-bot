# Namma Oota — ask the books

Finance answers for Namma Oota Kitchens (dummy data, Sep–Nov 2026, eight Bengaluru outlets). A person asks in chat, by voice, or on a call. The figure is added up from the workbook at that moment. It is not a report written ahead of time.

## Run it

```bash
pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:8000

The page is the channel you can try without an account. Mic uses the browser’s speech recognition (Chrome). Call listens, answers, and reads the answer back.

Telegram is the channel a customer already has. Text, a voice note, and a call all land on the same books.

```bash
set TELEGRAM_BOT_TOKEN=123456:abc
python telegram_bot.py
```

Create the token with [@BotFather](https://t.me/BotFather), then open the bot and send `/start`.

- Type a question. The reply is the answer plus a PDF.
- Send a voice note. ffmpeg converts it, speech recognition turns it into text (no API key), and the answer comes back as text and a voice message.
- Send `/call`, then talk in voice notes. Each one is answered out loud until `/hangup`.

A Groq or OpenAI key is optional. If `GROQ_API_KEY` or `OPENAI_API_KEY` is set, voice notes use that transcription instead. WhatsApp, Slack, and Signal each need an account on that service; this bot is the one that runs here. ffmpeg has to be on PATH.

## What a question hits

| Question | What is summed |
| --- | --- |
| How much did Zomato pay us in October, and does it match our sales? | `Aggregator payouts` → Amount received where payout date is in October. `Daily sales` → Net sales for Zomato in October. They are not the same number. The reply says why: commission, GST on commission, ads, TDS, penalties, and weeks that cross the month. |
| Which vendors haven't we paid, and how much do we owe them? | `Purchase invoices` → balance due, by vendor ID. As of 30 Nov 2026 this is the Vendor payables total. |
| Which outlet did best last month? | `Daily sales` → net sales. Last month is the previous calendar month. On 17 Dec 2026 that is November. |
| Compare Zomato payouts to sales by outlet. Which gap is biggest? | Same two sheets, per outlet. Gap = October net sales minus cash received in October. A second column is only the money the statement says did not arrive. |
| Which vendors are overdue, and what if we pay them this week? | Balance due where the due date is before 30 Nov 2026. Cash is the HDFC running balance that day, minus that overdue total. |

Every reply lists the sheet, the column, and the filter. PDF and Word use the same text.

## How the numbers are checked

`python -m unittest tests.test_tieout tests.test_questions`

`tests.test_tieout` reloads the Summary sheet and rebuilds it from Daily sales, Purchase invoices, Catering invoices, Aggregator payouts and the Bank statement. It also checks that opening balance + credits − debits equals the closing balance, that vendor payments on the bank equal amount paid on the bills, and that every payout UTR matches a bank credit to the paisa.

The question tests lock the three sample questions, the overdue cash question, the by-outlet gap, and a follow-up (“What about Swiggy?” keeps October).

The health line on the website is that same tie-out.

## Messy data

The loader fixes these before any sum, and the answer says when it did:

- Outlet spellings: Indira Nagar, Malleswaram, Kormangala. Petty cash uses BLR01-style codes. Both go through the Outlets sheet.
- Vendor names on bills (Shri/Sri, Laxmi/Lakshmi, shortened names). Matched on vendor ID.
- 40 purchase-invoice dates stored as text (`01-09-2026`, `02/09/26`, `04 Sep 2026`).
- Aggregator rows marked “Not received” with Difference left blank. Missing money is expected minus received.
- Bank narrations are cut short. Swiggy and Zomato credits are recognised from the narration and the UTR, not from the reference column.

## Assumptions

- Books close 30 Nov 2026. “Last month” follows the computer’s date. Set `NAMMA_TODAY=2026-12-17` to pin it. December is outside the pack, so “this month” in December is reported as November and the answer says so.
- “Zomato paid us in October” means amount received on a payout dated in October, not order-week sales.
- “Haven’t paid” includes part-paid bills and amounts not yet due. “Overdue” does not.
- A due date of 30 Nov 2026 is not yet due. That is what makes the aging match the Vendor payables sheet.
- Paying “this week” uses the latest HDFC balance in the pack. There is no December statement.
- “Delivery” means Swiggy and Zomato together.
- Signal has no normal bot API. WhatsApp needs a business account. Telegram plus this page cover typing, a voice note, and a call.

## How this was built

Written with Cursor’s coding agent (Grok). The agent does not invent the figures. Questions are parsed into filters. Python then sums the cells. If a question is not understood, the bot says so instead of guessing a number.
