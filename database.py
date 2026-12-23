"""Saves prices in Postgres."""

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
