"""Saves prices and news in Postgres and reads them back."""

from pathlib import Path

import psycopg
from psycopg.rows import dict_row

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
    """Save every price, or none if one fails."""
    rows = [(p.metal, p.kind, p.price_per_gram, p.source, p.price_time) for p in prices]
    _save(database_url, SAVE, rows)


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


SAVE_NEWS = """
    INSERT INTO news (url, title, publisher, published_at, topic, effect, summary)
    VALUES (%s, %s, %s, %s, %s, %s, %s)
    ON CONFLICT (url) DO NOTHING
"""

RECENT_NEWS = """
    SELECT id, title, publisher, url, published_at, topic, effect, summary
    FROM news
    WHERE published_at >= now() - make_interval(days => %s)
      AND (%s::text[] IS NULL OR topic = ANY(%s))
    ORDER BY published_at DESC
    LIMIT %s
"""


def save_news(database_url, items):
    """Save news items. An article that is already saved is left as it is."""
    rows = [
        (a.url, a.title, a.publisher, a.published_at, item.topic, item.effect, item.summary)
        for item in items
        for a in [item.article]
    ]
    _save(database_url, SAVE_NEWS, rows)


def get_saved_urls(database_url):
    """Return the links of all saved news, creating the table on the first run."""
    _save(database_url, SAVE_NEWS, [])
    with psycopg.connect(database_url, connect_timeout=20) as connection:
        return {url for (url,) in connection.execute("SELECT url FROM news")}


def get_recent_news(database_url, days, topics=None, limit=6):
    """Return the newest news as dictionaries. topics=None means every topic."""
    with psycopg.connect(database_url, connect_timeout=20, row_factory=dict_row) as connection:
        return connection.execute(RECENT_NEWS, [days, topics, topics, limit]).fetchall()


def _save(database_url, statement, rows):
    """Create the tables if needed, then save every row, or none if one fails."""
    with psycopg.connect(database_url, connect_timeout=20) as connection:
        with connection.cursor() as cursor:
            cursor.execute(SCHEMA.read_text(encoding="utf-8"))
            cursor.executemany(statement, rows)
