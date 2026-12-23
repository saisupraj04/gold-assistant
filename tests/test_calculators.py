"""Each expected number was worked out by hand. The sums are in the comments."""

from datetime import date, timedelta
from decimal import Decimal as D

import pytest

from calculators import calculate_final_cost, calculate_trend, estimate_indian_rate

TODAY = date(2026, 12, 23)


def days_ago(*pairs):
    return [(TODAY - timedelta(days=days), D(price)) for days, price in pairs]


def test_trend():
    history = days_ago((8, 500), (7, 100), (5, 120), (3, 110), (1, 90), (0, 999))
    trend = calculate_trend(D(115), TODAY, history, 7)

    # Day 8 is too old and day 0 is today, so 100, 120, 110 and 90 are compared.
    assert trend.days_compared == 4
    assert trend.days_cheaper == 3  # 100, 110 and 90
    assert trend.average == D("105.00")  # 420 / 4
    assert (trend.lowest, trend.highest) == (D(90), D(120))
    assert trend.change_percent == D("15.00")  # (115 - 100) / 100
    assert trend.difference_from_average_percent == D("9.52")  # 10 / 105 = 0.09523...
    assert trend.first_day == date(2026, 12, 16)
    assert trend.is_complete


def test_trend_when_the_price_fell():
    trend = calculate_trend(D(80), TODAY, days_ago((7, 100), (1, 80)), 7)
    assert trend.change_percent == D("-20.00")
    assert trend.days_cheaper == 0  # an equal price is not cheaper


@pytest.mark.parametrize("oldest, complete", [(90, True), (86, True), (85, False), (30, False)])
def test_trend_says_when_prices_are_missing(oldest, complete):
    trend = calculate_trend(D(100), TODAY, days_ago((oldest, 100), (1, 100)), 90)
    assert trend.is_complete is complete


def test_trend_without_past_prices():
    assert calculate_trend(D(100), TODAY, days_ago((0, 100)), 7) is None


def test_indian_rate():
    assert estimate_indian_rate(D("10769.11")) == D("12384.48")  # x 1.15 = 12384.4765


def test_bill_with_making_percent():
    bill = calculate_final_cost(10, 11000, making_percent=12)
    assert bill.metal == D(110000)  # 10 x 11,000
    assert bill.making_charges == D(13200)  # 12% of 110,000
    assert bill.gst == D(3696)  # 3% of 123,200
    assert bill.total == D(126896)


def test_bill_with_making_per_gram():
    bill = calculate_final_cost(8, 11000, making_per_gram=500)
    assert bill.making_charges == D(4000)  # 8 x 500
    assert bill.gst == D(2760)  # 3% of 92,000
    assert bill.total == D(94760)


def test_bill_for_a_coin_rounds_to_the_paisa():
    bill = calculate_final_cost(0.5, "12384.47")
    assert bill.metal == D("6192.24")  # 6192.235 rounds up
    assert bill.gst == D("185.77")  # 185.7672
    assert bill.total == D("6378.01")


@pytest.mark.parametrize(
    "values",
    [
        {"grams": 0, "rate_per_gram": 100},
        {"grams": -1, "rate_per_gram": 100},
        {"grams": 1, "rate_per_gram": 0},
        {"grams": "NaN", "rate_per_gram": 100},
        {"grams": 1, "rate_per_gram": 100, "making_percent": -1},
        {"grams": 1, "rate_per_gram": 100, "making_percent": 5, "making_per_gram": 5},
    ],
)
def test_impossible_bills_are_refused(values):
    with pytest.raises(ValueError):
        calculate_final_cost(**values)
