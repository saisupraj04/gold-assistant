"""These tests need an empty practice database, never the real one."""

import os
from datetime import datetime, timezone
from decimal import Decimal

import psycopg
import pytest

from database import save_prices
from metalcharts import Price

URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")
NOON = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)


@pytest.fixture
def query():
    with psycopg.connect(URL, autocommit=True) as connection:
        # The table is deleted afterwards, so refuse to touch a real database.
        assert "test" in connection.info.dbname, "Use a database with 'test' in its name."
        yield lambda sql: connection.execute(sql).fetchall()
        connection.execute("DROP TABLE IF EXISTS prices")


def test_saves_prices(query):
    save_prices(URL, [Price("gold_24k", "live", Decimal("12000.5"), NOON)])
    rows = query("SELECT metal, price_per_gram, source, price_time FROM prices")
    assert rows == [("gold_24k", Decimal("12000.5"), "MetalCharts", NOON)]


def test_same_price_twice_is_one_row(query):
    for amount in (100, 101):
        save_prices(URL, [Price("silver", "live", Decimal(amount), NOON)])
    assert query("SELECT price_per_gram FROM prices") == [(Decimal(101),)]


def test_saves_all_or_nothing(query):
    save_prices(URL, [])  # creates the table
    good = Price("silver", "live", Decimal(100), NOON)
    bad = Price("gold_24k", "live", Decimal(-1), NOON)
    with pytest.raises(psycopg.errors.CheckViolation):
        save_prices(URL, [good, bad])
    assert query("SELECT count(*) FROM prices") == [(0,)]
