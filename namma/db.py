"""Supabase Postgres access. The workbook is imported once; questions read these tables."""

from __future__ import annotations

import json
import os
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from urllib.parse import quote_plus

import pandas as pd

from namma.env import load_env

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = ROOT / "sql" / "schema.sql"
DATE_COLUMNS = {
    "date",
    "due",
    "period_from",
    "period_to",
    "payout_date",
    "closing_date",
    "bank_date",
}


def database_url() -> str:
    load_env()
    direct = os.environ.get("DATABASE_URL", "").strip()
    if direct:
        return direct
    password = os.environ.get("SUPABASE_DB_PASSWORD", "").strip()
    ref = os.environ.get("SUPABASE_PROJECT_REF", "").strip()
    if password and ref:
        encoded = quote_plus(password)
        host = os.environ.get("SUPABASE_POOLER_HOST", "aws-0-ap-south-1.pooler.supabase.com").strip()
        return f"postgresql://postgres.{ref}:{encoded}@{host}:6543/postgres"
    return ""


def connect():
    url = database_url()
    if not url:
        return None
    import psycopg

    return psycopg.connect(url, connect_timeout=20)


def apply_schema(conn) -> None:
    sql = SCHEMA.read_text(encoding="utf-8")
    with conn.cursor() as cur:
        for statement in sql.split(";"):
            statement = statement.strip()
            if statement:
                cur.execute(statement)
    conn.commit()


def table_count(conn, table: str) -> int:
    allowed = {
        "daily_sales",
        "aggregator_payouts",
        "purchase_invoices",
        "vendors",
        "catering_invoices",
        "petty_cash",
        "cash_upi_variance",
        "bank_statement",
        "outlets",
        "book_meta",
    }
    if table not in allowed:
        raise ValueError(table)
    with conn.cursor() as cur:
        cur.execute(f"select count(*) from {table}")
        return int(cur.fetchone()[0])


def _date(value):
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if pd.isna(value):
        return None
    if hasattr(value, "date"):
        return value.date()
    return value


def _records(frame: pd.DataFrame) -> list[dict]:
    rows = []
    for record in frame.to_dict("records"):
        clean = {}
        for key, value in record.items():
            if value is None or (isinstance(value, float) and pd.isna(value)):
                clean[key] = None
            else:
                clean[key] = value
        rows.append(clean)
    return rows


def replace_books(conn, books) -> None:
    """Write the cleaned workbook into Supabase. Safe to run again."""
    apply_schema(conn)
    tables = [
        "daily_sales",
        "aggregator_payouts",
        "purchase_invoices",
        "vendors",
        "catering_invoices",
        "petty_cash",
        "cash_upi_variance",
        "bank_statement",
        "outlets",
        "book_meta",
    ]
    with conn.cursor() as cur:
        for table in tables:
            cur.execute(f"truncate table {table} restart identity cascade")

        cur.execute(
            """
            insert into book_meta
              (id, opening_balance, closing_balance, closing_date, text_dates, blank_shortfall, fixes)
            values (1, %s, %s, %s, %s, %s, %s::jsonb)
            """,
            (
                int(books.opening_balance),
                int(books.closing_balance),
                books.closing_date,
                int(books.text_dates),
                int(books.blank_shortfall),
                json.dumps(
                    [
                        {"kind": kind, "raw": raw, "canon": canon, "n": int(n)}
                        for (kind, raw, canon), n in books.fixes.items()
                    ]
                ),
            ),
        )

        cur.executemany(
            "insert into outlets (code, name, swiggy_id, zomato_id) values (%s, %s, %s, %s)",
            [
                (row.get("code"), row.get("name"), row.get("swiggy_id"), row.get("zomato_id"))
                for row in _records(books.outlets)
            ],
        )
        cur.executemany(
            """
            insert into daily_sales (
              sale_date, month, outlet, channel, orders, gross, discount, loyalty, net, gst, billed,
              cash, upi, card, collected, commission, gst_comm, penalty
            ) values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """,
            [
                (
                    _date(row["date"]), row["month"], row["outlet"], row["channel"], int(row["orders"]),
                    int(row["gross"]), int(row["discount"]), int(row["loyalty"]), int(row["net"]),
                    int(row["gst"]), int(row["billed"]), int(row["cash"]), int(row["upi"]), int(row["card"]),
                    int(row["collected"]), int(row["commission"]), int(row["gst_comm"]), int(row["penalty"]),
                )
                for row in _records(books.sales)
            ],
        )
        cur.executemany(
            "insert into vendors (id, name, category, status, credit_days) values (%s,%s,%s,%s,%s)",
            [
                (row["id"], row["name"], row.get("category"), row.get("status"), row.get("credit_days"))
                for row in _records(books.vendors)
            ],
        )
        cur.executemany(
            """
            insert into purchase_invoices (
              invoice, invoice_date, vendor_id, bill_name, vendor, bill_to, category, description,
              total, due, paid, balance, status
            ) values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """,
            [
                (
                    row["invoice"], _date(row["date"]), row["vendor_id"], row["bill_name"], row["vendor"],
                    row["bill_to"], row["category"], row["description"], int(row["total"]), _date(row["due"]),
                    int(row["paid"]), int(row["balance"]), row["status"],
                )
                for row in _records(books.purchases)
            ],
        )
        cur.executemany(
            """
            insert into aggregator_payouts (
              id, aggregator, restaurant_id, outlet, period_from, period_to, orders, net_value,
              commission, gst_comm, penalty, ads, tds, expected, payout_date, received, utr,
              difference, status, remarks
            ) values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """,
            [
                (
                    row["id"], row["aggregator"], row["restaurant_id"], row["outlet"],
                    _date(row["period_from"]), _date(row["period_to"]), int(row["orders"]),
                    int(row["net_value"]), int(row["commission"]), int(row["gst_comm"]), int(row["penalty"]),
                    int(row["ads"]), int(row["tds"]), int(row["expected"]), _date(row["payout_date"]),
                    int(row["received"]), row["utr"], int(row["difference"]), row["status"], row["remarks"],
                )
                for row in _records(books.payouts)
            ],
        )
        cur.executemany(
            """
            insert into catering_invoices
              (invoice, invoice_date, client, outlet, total, due, received, balance, status)
            values (%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """,
            [
                (
                    row["invoice"], _date(row["date"]), row["client"], row["outlet"], int(row["total"]),
                    _date(row["due"]), int(row["received"]), int(row["balance"]), row["status"],
                )
                for row in _records(books.catering)
            ],
        )
        cur.executemany(
            """
            insert into petty_cash (entry_date, month, outlet, item, paid_to, amount, bill, cashier)
            values (%s,%s,%s,%s,%s,%s,%s,%s)
            """,
            [
                (
                    _date(row["date"]), row["month"], row["outlet"], row["item"], row["paid_to"],
                    int(row["amount"]), row["bill"], row["cashier"],
                )
                for row in _records(books.petty)
            ],
        )
        cur.executemany(
            """
            insert into cash_upi_variance (
              entry_date, month, outlet, cashier, cash_pos, upi_pos, cash_counted, upi_report,
              cash_diff, upi_diff, net_diff, remarks
            ) values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """,
            [
                (
                    _date(row["date"]), row["month"], row["outlet"], row["cashier"],
                    int(row["cash_pos"]), int(row["upi_pos"]), int(row["cash_counted"]), int(row["upi_report"]),
                    int(row["cash_diff"]), int(row["upi_diff"]), int(row["net_diff"]), row["remarks"],
                )
                for row in _records(books.variance)
            ],
        )
        cur.executemany(
            """
            insert into bank_statement
              (txn_date, narration, ref, dr, cr, balance, category, outlet, utr)
            values (%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """,
            [
                (
                    _date(row["date"]), row["narration"], row["ref"], int(row["dr"]), int(row["cr"]),
                    int(row["balance"]), row["category"], row["outlet"], row["utr"],
                )
                for row in _records(books.bank)
            ],
        )
    conn.commit()


def _frame(conn, sql: str) -> pd.DataFrame:
    with conn.cursor() as cur:
        cur.execute(sql)
        columns = [item.name for item in cur.description]
        rows = cur.fetchall()
    frame = pd.DataFrame(rows, columns=columns)
    for column in frame.columns:
        if column in DATE_COLUMNS:
            frame[column] = frame[column].map(_date)
    return frame


def load_from_db():
    """Rebuild the in-memory Books object from Supabase. Returns None if DB is not configured."""
    conn = connect()
    if conn is None:
        return None
    from namma.books import Books, _attach_bank_credits

    try:
        apply_schema(conn)
        if table_count(conn, "daily_sales") == 0:
            return None
        books = Books.__new__(Books)
        with conn.cursor() as cur:
            cur.execute(
                "select opening_balance, closing_balance, closing_date, text_dates, blank_shortfall, fixes from book_meta where id = 1"
            )
            meta = cur.fetchone()
        books.opening_balance = int(meta[0])
        books.closing_balance = int(meta[1])
        books.closing_date = _date(meta[2])
        books.text_dates = int(meta[3])
        books.blank_shortfall = int(meta[4])
        fixes = meta[5] if isinstance(meta[5], list) else json.loads(meta[5] or "[]")
        books.fixes = Counter({(item["kind"], item["raw"], item["canon"]): int(item["n"]) for item in fixes})

        books.outlets = _frame(conn, "select code, name, swiggy_id, zomato_id from outlets")
        books.sales = _frame(
            conn,
            """
            select sale_date as date, month, outlet, channel, orders, gross, discount, loyalty, net, gst, billed,
                   cash, upi, card, collected, commission, gst_comm, penalty
            from daily_sales
            """,
        )
        books.vendors = _frame(conn, "select id, name, category, status, credit_days from vendors")
        books.purchases = _frame(
            conn,
            """
            select invoice, invoice_date as date, vendor_id, bill_name, vendor, bill_to, category, description,
                   total, due, paid, balance, status
            from purchase_invoices
            """,
        )
        books.payouts = _frame(
            conn,
            """
            select id, aggregator, restaurant_id, outlet, period_from, period_to, orders, net_value, commission,
                   gst_comm, penalty, ads, tds, expected, payout_date, received, utr, difference, status, remarks
            from aggregator_payouts
            """,
        )
        books.catering = _frame(
            conn,
            """
            select invoice, invoice_date as date, client, outlet, total, due, received, balance, status
            from catering_invoices
            """,
        )
        books.petty = _frame(
            conn,
            "select entry_date as date, month, outlet, item, paid_to, amount, bill, cashier from petty_cash",
        )
        books.variance = _frame(
            conn,
            """
            select entry_date as date, month, outlet, cashier, cash_pos, upi_pos, cash_counted, upi_report,
                   cash_diff, upi_diff, net_diff, remarks
            from cash_upi_variance
            """,
        )
        books.bank = _frame(
            conn,
            "select txn_date as date, narration, ref, dr, cr, balance, category, outlet, utr from bank_statement order by id",
        )
        _attach_bank_credits(books)
        return books
    finally:
        conn.close()


def ensure_loaded(books) -> bool:
    """Import cleaned books into an empty Supabase project. Returns True if DB is in use."""
    conn = connect()
    if conn is None:
        return False
    try:
        apply_schema(conn)
        if table_count(conn, "daily_sales") == 0:
            replace_books(conn, books)
        return True
    finally:
        conn.close()
