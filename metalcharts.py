"""Gets gold and silver prices, in rupees per gram, from the MetalCharts API.

API guide: https://metalcharts.org/metals-api/docs
"""

import time
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal

import requests

BASE_URL = "https://api.metalcharts.org"
SOURCE = "MetalCharts"
SYMBOLS = {"XAU": "gold_24k", "XAG": "silver"}
PURITY_22K = Decimal(22) / Decimal(24)
MAX_TRIES = 3


class PriceError(Exception):
    """The price service failed, or sent something we should not save."""


@dataclass(frozen=True)
class Price:
    metal: str
    kind: str
    price_per_gram: Decimal
    price_time: datetime
    source: str = SOURCE


def fetch_live_prices(api_key):
    """Return the latest 24K gold, 22K gold and silver prices. Uses 1 API credit."""
    body = _get("/v1/prices", api_key, symbols=",".join(SYMBOLS))
    prices = []
    for symbol, metal in SYMBOLS.items():
        quote = (body.get("data") or {}).get(symbol)
        if not quote:
            raise PriceError(f"No price for {symbol} in the response.")
        # A price in dollars or per ounce would look fine but be badly wrong.
        if quote.get("currency") != "INR" or quote.get("unit") != "g":
            raise PriceError(f"{symbol} is not priced in rupees per gram, so it was not saved.")
        prices += _with_22k(metal, "live", quote.get("price"), quote.get("timestamp"))
    return prices


def fetch_daily_prices(api_key, live_prices):
    """Return closing prices for the last 30 days. Uses about 4 API credits."""
    live = {price.metal: price.price_per_gram for price in live_prices}
    today = datetime.now(timezone.utc).date()
    prices = []
    for symbol, metal in SYMBOLS.items():
        body = _get(f"/v1/history/{symbol}", api_key, range="1M", interval="1d")
        days = []
        for bar in body.get("data") or []:
            days += _with_22k(metal, "daily", bar.get("close"), bar.get("timestamp"))
        # Today's closing price is not final yet.
        days = [price for price in days if price.price_time.date() < today]
        if not days:
            raise PriceError(f"No past prices for {symbol} in the response.")
        # History does not state its currency or unit, so compare it with the live price.
        for price in days:
            if not Decimal("0.5") < price.price_per_gram / live[price.metal] < 2:
                raise PriceError(f"Past {symbol} prices don't fit today's price, so none were saved.")
        prices += days
    return prices


def _with_22k(metal, kind, value, timestamp):
    """Build a Price, plus the 22K price (22/24 of 24K) when the metal is gold."""
    price = Price(metal, kind, _to_price(value), _to_time(timestamp))
    if metal != "gold_24k":
        return [price]
    return [price, Price("gold_22k", kind, price.price_per_gram * PURITY_22K, price.price_time)]


def _to_price(value):
    if isinstance(value, bool) or not isinstance(value, (int, Decimal)) or value <= 0:
        raise PriceError(f"Expected a price above zero but got {value!r}.")
    return Decimal(value)


def _to_time(value):
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        raise PriceError(f"Expected a date and time but got {value!r}.") from None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _get(path, api_key, **params):
    """Call the API, trying again when the problem is likely to be temporary."""
    for attempt in range(1, MAX_TRIES + 1):
        try:
            response = requests.get(
                BASE_URL + path,
                params={"currency": "INR", "unit": "g", **params},
                headers={"Authorization": f"Bearer {api_key}"},
                timeout=20,
            )
        except (requests.ConnectionError, requests.Timeout):
            problem = "Could not reach MetalCharts."
        else:
            if response.status_code < 500:
                return _read(response)
            problem = f"MetalCharts has a problem (error {response.status_code})."
        if attempt < MAX_TRIES:
            time.sleep(2 * attempt)
    raise PriceError(f"{problem} Tried {MAX_TRIES} times.")


def _read(response):
    if response.status_code == 401:
        raise PriceError("MetalCharts rejected the API key. Check METALCHARTS_API_KEY.")
    if response.status_code == 429:
        raise PriceError("The MetalCharts call limit is used up. Try again later.")
    if response.status_code != 200:
        raise PriceError(f"MetalCharts refused the request (error {response.status_code}).")
    try:
        body = response.json(parse_float=Decimal)  # Decimal keeps money exact
    except ValueError:
        raise PriceError("MetalCharts sent a reply that is not JSON.") from None
    if not isinstance(body, dict) or not body.get("success"):
        raise PriceError("MetalCharts did not report success.")
    return body
