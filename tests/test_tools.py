from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

import tools
from tools import DECLARATIONS, Tools

# 23 December in UTC, but already 24 December in India.
NOW = datetime(2026, 12, 23, 19, 46, tzinfo=timezone.utc)
TODAY = date(2026, 12, 23)


@pytest.fixture
def toolbox(monkeypatch):
    """Tools with saved prices of 100 today, 80 yesterday and 90 the day before."""
    history = [(TODAY - timedelta(days=n), Decimal(price)) for n, price in [(2, 90), (1, 80), (0, 100)]]
    monkeypatch.setattr(
        tools, "get_current_price", lambda url, metal: (Decimal(100), NOW, "MetalCharts")
    )
    monkeypatch.setattr(tools, "get_price_history", lambda url, metal: history)
    return Tools("no database needed")


def test_every_declared_tool_exists(toolbox):
    assert {tool["name"] for tool in DECLARATIONS} == set(toolbox._functions)


def test_current_price_includes_import_duty(toolbox):
    result = toolbox.run("get_current_price", {"metal": "silver"})
    assert result["rate_per_gram"] == "115.00"  # 100 + 15%
    assert result["date"] == "24 December 2026, 01:16 AM India time"
    assert result["source"] == "MetalCharts"


def test_history_keeps_to_the_days_asked_for(toolbox):
    result = toolbox.run("get_price_history", {"metal": "silver", "days": 1})
    assert result["rates"] == [
        {"date": "2026-12-22", "rate_per_gram": "92.00"},
        {"date": "2026-12-23", "rate_per_gram": "115.00"},
    ]


def test_trend_uses_the_same_kind_of_rate_as_the_current_price(toolbox):
    result = toolbox.run("calculate_trend", {"metal": "silver"})
    assert result["rate_per_gram_today"] == "115.00"
    week, month, quarter = result["periods"]
    assert week["average_rate"] == "97.75"  # (103.50 + 92) / 2
    assert week["days_cheaper_than_today"] == 2
    assert "2026-12-21" in quarter["warning"]


def test_bill(toolbox):
    result = toolbox.run(
        "calculate_final_cost", {"metal": "gold_22k", "grams": 10, "making_percent": 12}
    )
    # 1,150 metal + 138 making = 1,288. GST is 38.64.
    assert (result["metal_cost"], result["making_charges"]) == ("1150.00", "138.00")
    assert (result["gst"], result["total"]) == ("38.64", "1326.64")
    assert "warning" not in result


def test_bill_with_jeweller_rate_and_no_making_charge(toolbox):
    result = toolbox.run(
        "calculate_final_cost", {"metal": "gold_22k", "grams": 8, "jeweller_rate_per_gram": 11500}
    )
    assert result["total"] == "94760.00"  # 92,000 + 3%
    assert "NOT in this total" in result["warning"]


@pytest.mark.parametrize(
    "name, arguments",
    [
        ("sell_gold", {"metal": "silver"}),
        ("get_current_price", {"metal": "platinum"}),
        ("get_current_price", {}),
        ("get_price_history", {"metal": "silver", "days": 500}),
        ("get_price_history", {"metal": "silver", "days": "five"}),
        ("calculate_final_cost", {"metal": "silver"}),
        ("calculate_final_cost", {"metal": "silver", "grams": -5}),
        ("calculate_final_cost", {"metal": "silver", "grams": "ten"}),
        ("calculate_trend", {"metal": "silver", "surprise": 1}),
        ("search_news", {"days": 99}),
        ("search_news", {"days": 7, "topic": "cricket"}),
    ],
)
def test_bad_requests_become_errors_the_ai_can_read(toolbox, name, arguments):
    assert "error" in toolbox.run(name, arguments)


def test_no_saved_price_is_an_error(toolbox, monkeypatch):
    monkeypatch.setattr(tools, "get_current_price", lambda url, metal: None)
    assert "no price" in toolbox.run("get_current_price", {"metal": "silver"})["error"]


def test_news_is_given_without_its_link(toolbox, monkeypatch):
    item = {
        "id": 153,
        "title": "Rupee falls",
        "publisher": "Example News",
        "url": "https://example.com/rupee",
        "published_at": NOW,
        "topic": "rupee_dollar",
        "effect": "may_raise_prices",
        "summary": "The rupee fell.",
    }
    monkeypatch.setattr(tools, "get_recent_news", lambda url, days, topics: [item])
    result = toolbox.run("search_news", {"days": 7})
    assert result["news"][0]["date"] == "24 December 2026"
    assert "https" not in str(result)
    assert toolbox.news_found == {153: item}  # Python keeps the link


def test_no_news_is_said_plainly(toolbox, monkeypatch):
    monkeypatch.setattr(tools, "get_recent_news", lambda url, days, topics: [])
    assert "No news" in toolbox.run("search_news", {"days": 7})["warning"]
