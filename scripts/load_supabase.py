"""Clean the workbook and write it into Supabase. Safe to run again."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from namma.books import Books
from namma.db import connect, replace_books, table_count


def main():
    conn = connect()
    if conn is None:
        raise SystemExit("Set DATABASE_URL in .env, then run this again.")
    books = Books.load()
    replace_books(conn, books)
    print(
        "loaded",
        table_count(conn, "daily_sales"),
        "sales rows,",
        table_count(conn, "purchase_invoices"),
        "purchase invoices,",
        table_count(conn, "aggregator_payouts"),
        "payouts",
    )
    conn.close()


if __name__ == "__main__":
    main()
