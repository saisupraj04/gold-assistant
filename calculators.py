"""The maths: price trends, the estimated Indian rate, and the final bill.

Nothing here uses the internet or the database, so every result can be checked by hand.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

# Import duty on gold and silver since 13 May 2026: 10% customs duty + 5% AIDC.
# Update this if the government changes it.
IMPORT_DUTY_PERCENT = Decimal(15)

# GST is 3% of the whole jewellery price, making charges included, even when the
# making charge is listed separately. Source: GST Council FAQ, question 7.
# https://gstcouncil.gov.in/sites/default/files/2024-02/sectoral-fq-gems-jewellery.pdf
GST_PERCENT = Decimal(3)

WINDOWS = (7, 30, 90)
# Markets close at weekends and on holidays, so a window may start a few days late.
MAX_GAP = timedelta(days=4)


@dataclass(frozen=True)
class Trend:
    window_days: int
    is_complete: bool  # False when we have not saved prices for the whole window
    first_day: date
    days_compared: int
    days_cheaper: int  # past days with a price below today's
    average: Decimal
    lowest: Decimal
    highest: Decimal
    change_percent: Decimal  # from first_day to today
    difference_from_average_percent: Decimal


@dataclass(frozen=True)
class Bill:
    metal: Decimal
    making_charges: Decimal
    gst: Decimal
    total: Decimal


def calculate_trend(current_price, today, history, window_days):
    """Compare today's price with earlier days. Returns None if there are none.

    history is a list of (day, price) pairs, oldest first.
    """
    start = today - timedelta(days=window_days)
    past = [(day, price) for day, price in history if start <= day < today]
    if not past:
        return None
    first_day, first_price = past[0]
    prices = [price for _, price in past]
    average = sum(prices) / len(prices)
    return Trend(
        window_days=window_days,
        is_complete=first_day - start <= MAX_GAP,
        first_day=first_day,
        days_compared=len(prices),
        days_cheaper=sum(price < current_price for price in prices),
        average=_round(average),
        lowest=_round(min(prices)),
        highest=_round(max(prices)),
        change_percent=_percent_change(first_price, current_price),
        difference_from_average_percent=_percent_change(average, current_price),
    )


def estimate_indian_rate(market_price):
    """Add import duty to the world market price. GST is added later, on the bill."""
    return _round(market_price * (100 + IMPORT_DUTY_PERCENT) / 100)


def calculate_final_cost(grams, rate_per_gram, making_percent=0, making_per_gram=0):
    """Work out the bill. Jewellers quote making charges as a % or as rupees per gram."""
    grams, rate_per_gram = _number(grams), _number(rate_per_gram)
    making_percent, making_per_gram = _number(making_percent), _number(making_per_gram)
    if grams <= 0 or rate_per_gram <= 0:
        raise ValueError("Weight and rate must be above zero.")
    if making_percent < 0 or making_per_gram < 0:
        raise ValueError("Making charges can't be negative.")
    if making_percent and making_per_gram:
        raise ValueError("Give making charges as a percentage or per gram, not both.")

    metal = _round(grams * rate_per_gram)
    making = _round(metal * making_percent / 100 + grams * making_per_gram)
    gst = _round((metal + making) * GST_PERCENT / 100)
    return Bill(metal, making, gst, metal + making + gst)


def _number(value):
    number = Decimal(str(value))  # str first, so 0.1 stays exactly 0.1
    if not number.is_finite():
        raise ValueError(f"{value!r} is not a usable number.")
    return number


def _percent_change(old, new):
    return _round((new - old) / old * 100)


def _round(value):
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
