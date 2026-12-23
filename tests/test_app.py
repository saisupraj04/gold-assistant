"""Opens the website without a browser, using prepared prices, news and answers."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import psycopg
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

import agent
import database
from agent import Answer
from gemini import GeminiError

APP = str(Path(__file__).parents[1] / "app.py")
NOW = datetime(2026, 12, 23, 12, 37, tzinfo=timezone.utc)
TODAY = date(2026, 12, 23)
NEWS = {
    "id": 1,
    "title": "Rupee falls [click](https://bad.example)",
    "publisher": "Example News",
    "url": "https://news.example/rupee?id=1",
    "published_at": NOW,
    "topic": "rupee_dollar",
    "effect": "may_raise_prices",
    "summary": "The rupee fell 0.4%.",
}


@pytest.fixture
def site(monkeypatch):
    history = [(TODAY - timedelta(days=n), Decimal(9000 + n)) for n in range(23, 0, -1)]
    monkeypatch.setenv("DATABASE_URL", "not used")
    monkeypatch.setenv("GEMINI_API_KEY", "not used")
    monkeypatch.setattr("settings.ENV_FILE", Path("no such file"))
    monkeypatch.setattr(
        database, "get_current_price", lambda url, metal: (Decimal(10000), NOW, "MetalCharts")
    )
    monkeypatch.setattr(database, "get_price_history", lambda url, metal: history)
    monkeypatch.setattr(database, "get_recent_news", lambda url, days, limit: [NEWS])
    st.cache_data.clear()
    return AppTest.from_file(APP, default_timeout=20)


def words(page):
    parts = [*page.markdown, *page.caption, *page.info, *page.warning, *page.error]
    boxes = [box.proto.body for box in page.get("html")]
    return "\n".join([*boxes, *(part.value for part in parts)])


def test_rate_and_trend(site):
    page = site.run()
    assert not page.exception
    assert "₹11,500.00" in words(page)  # 10,000 + 15%
    assert "▲ 11.10% since 22 Dec" in words(page)  # 10,000 is 11.099% more than 9,001
    assert "higher than most days" in words(page)
    assert "23 December 2026, 06:07 PM India time" in words(page)


def test_bill(site):
    page = site.run()
    page.number_input[0].set_value(10.0)
    page.number_input[1].set_value(12.0)
    page.run()
    # 1,15,000 metal + 13,800 making = 1,28,800. GST is 3,864.
    assert "<span>Total</span><span>₹1,32,664.00</span>" in words(page)


def test_news_text_cannot_add_links(site):
    text = words(site.run())
    assert "(https://news.example/rupee?id=1)" in text
    assert "](https://bad.example)" not in text


def test_chat(site, monkeypatch):
    monkeypatch.setattr(agent.Agent, "ask", lambda self, question: Answer("It fell.", [], [NEWS]))
    page = site.run()
    page.chat_input[0].set_value("Why?").run()
    assert not page.exception
    assert len(page.chat_message) == 2
    assert "It fell" in words(page)


def test_example_question(site, monkeypatch):
    asked = []
    monkeypatch.setattr(
        agent.Agent, "ask", lambda self, question: asked.append(question) or Answer("It fell.")
    )
    page = site.run()
    page.button[0].click().run()
    assert not page.exception
    assert len(asked) == 1
    assert len(page.chat_message) == 2


def test_chat_when_gemini_is_busy(site, monkeypatch):
    def fail(self, question):
        raise GeminiError("limit")

    monkeypatch.setattr(agent.Agent, "ask", fail)
    page = site.run()
    page.chat_input[0].set_value("Why?").run()
    assert not page.exception
    assert "busy" in words(page)


def test_database_failure_is_explained_without_details(site, monkeypatch):
    def fail(*args, **options):
        raise psycopg.OperationalError("password SECRET")

    monkeypatch.setattr(database, "get_current_price", fail)
    page = site.run()
    assert not page.exception
    assert "can't reach the saved rates" in words(page)
    assert "SECRET" not in words(page)


def test_missing_key(site, monkeypatch):
    monkeypatch.delenv("DATABASE_URL")
    page = site.run()
    assert not page.exception
    assert "not set up yet" in words(page)
