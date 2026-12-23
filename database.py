"""Saves prices in Postgres and reads them back."""

from pathlib import Path

import psycopg

SCHEMA = Path(__file__).with_name("schema.sql")

# Fetching the same price twice, for example at a weekend, updates one row
# instead of adding a copy.
SAVE = """
    INSERT INTO prices (metal, kind, price_per_gram, source, price_time)
    VALUES (%s, %s, %s, %s, %s)
    ON CONFLICT (metal, kind, price_time) DO UPDATE
    SET price_per_gram = EXCLUDED.price_per_gram,
        source = EXCLUDED.source,
        fetched_at = now()
"""


def save_prices(database_url, prices):
    """Create the table if needed, then save every price, or none if one fails."""
    rows = [(p.metal, p.kind, p.price_per_gram, p.source, p.price_time) for p in prices]
    with psycopg.connect(database_url, connect_timeout=20) as connection:
        with connection.cursor() as cursor:
            cursor.execute(SCHEMA.read_text(encoding="utf-8"))
            cursor.executemany(SAVE, rows)


# One price per day: the closing price if we have it, otherwise that day's last live rate.
DAILY = """
    SELECT DISTINCT ON (day) (price_time AT TIME ZONE 'UTC')::date AS day, price_per_gram
    FROM prices
    WHERE metal = %s
    ORDER BY day, kind = 'daily' DESC, price_time DESC
"""

LATEST = """
    SELECT price_per_gram, price_time, source
    FROM prices
    WHERE metal = %s AND kind = 'live'
    ORDER BY price_time DESC
    LIMIT 1
"""


def get_current_price(database_url, metal):
    """Return (price per gram, time, source) of the latest live rate, or None."""
    with psycopg.connect(database_url, connect_timeout=20) as connection:
        return connection.execute(LATEST, [metal]).fetchone()


def get_price_history(database_url, metal):
    """Return a list of (day, price per gram), oldest first, with one price per day."""
    with psycopg.connect(database_url, connect_timeout=20) as connection:
        return connection.execute(DAILY, [metal]).fetchall()
