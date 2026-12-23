from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
import requests

import metalcharts
from metalcharts import PriceError, fetch_daily_prices, fetch_live_prices


def reply(body, status=200):
    response = requests.Response()
    response.status_code = status
    response._content = body if isinstance(body, bytes) else body.encode()
    return response


def live_body(currency="INR", unit="g", gold="12000.50"):
    def quote(price):
        return (
            f'{{"price": {price}, "currency": "{currency}", "unit": "{unit}",'
            ' "timestamp": "2026-12-23T10:00:00.000Z"}'
        )

    return f'{{"success": true, "data": {{"XAU": {quote(gold)}, "XAG": {quote("150.25")}}}}}'


@pytest.fixture
def api(monkeypatch):
    """Replace the internet with a list of prepared replies, and record each call."""
    replies, calls = [], []

    def fake_get(url, **kwargs):
        calls.append((url, kwargs))
        result = replies.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(metalcharts.requests, "get", fake_get)
    monkeypatch.setattr(metalcharts.time, "sleep", lambda seconds: None)
    return replies, calls


def test_live_prices(api):
    replies, calls = api
    replies.append(reply(live_body()))
    prices = {price.metal: price for price in fetch_live_prices("my-key")}

    assert prices["gold_24k"].price_per_gram == Decimal("12000.50")
    assert round(prices["gold_22k"].price_per_gram, 4) == Decimal("11000.4583")
    assert prices["silver"].price_per_gram == Decimal("150.25")
    assert prices["silver"].price_time == datetime(2026, 12, 23, 10, tzinfo=timezone.utc)

    [(url, options)] = calls  # one call covers both metals
    assert url == "https://api.metalcharts.org/v1/prices"
    assert options["params"] == {"currency": "INR", "unit": "g", "symbols": "XAU,XAG"}
    assert options["headers"] == {"Authorization": "Bearer my-key"}


@pytest.mark.parametrize(
    "body",
    [
        live_body(currency="USD"),
        live_body(unit="toz"),
        live_body(gold="0"),
        live_body(gold="null"),
        '{"success": true, "data": {}}',
        '{"success": false}',
        "not json",
    ],
)
def test_bad_replies_are_refused(api, body):
    api[0].append(reply(body))
    with pytest.raises(PriceError):
        fetch_live_prices("my-key")


@pytest.mark.parametrize("status", [400, 401, 403, 429])
def test_refusals_are_not_retried(api, status):
    replies, calls = api
    replies.append(reply("{}", status))
    with pytest.raises(PriceError) as error:
        fetch_live_prices("my-key")
    assert len(calls) == 1
    assert "my-key" not in str(error.value)


def test_temporary_problems_are_retried(api):
    api[0].extend([requests.ConnectionError(), reply("", 503), reply(live_body())])
    assert len(fetch_live_prices("my-key")) == 3


def test_gives_up_after_three_tries(api):
    api[0].extend([reply("", 503)] * 3)
    with pytest.raises(PriceError, match="Tried 3 times"):
        fetch_live_prices("my-key")


def history_body(price):
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    bars = ",".join(
        f'{{"timestamp": "{(today - timedelta(days=days)).isoformat()}", "close": {price}}}'
        for days in (2, 1, 0)
    )
    return f'{{"success": true, "data": [{bars}]}}'


def test_daily_prices_leave_out_today(api):
    api[0].extend([reply(live_body()), reply(history_body(11900)), reply(history_body(149))])
    daily = fetch_daily_prices("my-key", fetch_live_prices("my-key"))
    assert len(daily) == 6  # 2 finished days for each of 24K, 22K and silver
    assert {price.kind for price in daily} == {"daily"}


def test_daily_prices_in_the_wrong_unit_are_refused(api):
    api[0].extend([reply(live_body()), reply(history_body(4300))])  # dollars per ounce
    with pytest.raises(PriceError, match="don't fit"):
        fetch_daily_prices("my-key", fetch_live_prices("my-key"))
