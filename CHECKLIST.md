# Friday verification

Run this before a demo or a submission. Pin the date so “last month” stays November.

```bash
set NAMMA_TODAY=2026-12-17
python -m unittest tests.test_tieout tests.test_questions
```

## Numbers that must still match the sheet

- Zomato paid in October: ₹23,00,066.65. October Zomato net sales: ₹28,83,611. They do not match.
- Follow-up “What about Swiggy?” keeps October.
- Unpaid vendors: ₹42,11,215.50. Largest is Ashirwad Oil Mills & Sons.
- Last month best outlet: Koramangala, ₹24,01,319.
- Overdue: ₹18,60,082.70. Bank: ₹1,91,65,031.95. Cash left is bank minus overdue.

## Interview questions that failed last time

- “What is the percentage of UPI among total orders placed in the outlet?”
  The sheet has an orders count and UPI rupees. It does not have a UPI order count. The reply must refuse to invent that percentage, and may give UPI share of collections.
- “What is upi sales percentage for dine-in in oct ?”
  Must return UPI share of dine-in collections, not October dine-in net sales ₹68,59,651.

## Supabase

- `DATABASE_URL` is set, and it is not the Love Chat or Health Care project.
- `python scripts/load_supabase.py` has been run once after a schema change.
- `/api/health` reports `"source": "supabase"` and the Summary checks still pass.
- Daily sales row count in Supabase matches the workbook.

## Founder channels

- Website answer shows the headline first. Breakdown and sources stay folded.
- Telegram voice note comes back as a short text plus a spoken reply.
- `/brief` names last month’s best outlet, overdue cash, and the bank balance.
- WhatsApp webhook answers typed questions only after `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_ID`, and `WHATSAPP_VERIFY_TOKEN` are set.

## Do not

- Commit `.env` or print the bot token or database password.
- Start a second Telegram poller while Render is already polling.
- Put this finance data into another product’s Supabase project.
