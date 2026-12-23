"""Show the price trend and an example bill, using the saved prices.

python check_price.py gold_22k --grams 10 --making 12
python check_price.py gold_22k --grams 10 --making 12 --rate 11500   (your jeweller's rate)
"""

import argparse
import sys
from datetime import timezone
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

import psycopg

from calculators import WINDOWS, calculate_final_cost, calculate_trend, estimate_indian_rate
from database import get_current_price, get_price_history
from formatting import rupees
from settings import read_settings

INDIA = ZoneInfo("Asia/Kolkata")


def number(text):
    try:
        return Decimal(text.replace(",", ""))
    except InvalidOperation:
        raise argparse.ArgumentTypeError(f"{text!r} is not a number") from None


def print_trend(trend, window_days):
    if trend is None:
        print(f"\nLast {window_days} days: no earlier prices saved yet")
        return
    note = "" if trend.is_complete else f" (we only have prices since {trend.first_day:%d %b %Y})"
    print(f"\nLast {window_days} days{note}")
    print(f"  Higher than {trend.days_cheaper} of the {trend.days_compared} days with a price")
    print(f"  Change since {trend.first_day:%d %b}: {trend.change_percent:+}%")
    print(f"  Average {rupees(trend.average)} (today is {trend.difference_from_average_percent:+}%)")
    print(f"  Lowest {rupees(trend.lowest)}, highest {rupees(trend.highest)}")


def main():
    parser = argparse.ArgumentParser(description="Show the price trend and an example bill.")
    parser.add_argument("metal", choices=["gold_24k", "gold_22k", "silver"])
    parser.add_argument("--grams", type=number, default=Decimal(10))
    parser.add_argument("--making", type=number, default=Decimal(0), help="making charges in %%")
    parser.add_argument("--rate", type=number, help="your jeweller's rate per gram, before GST")
    args = parser.parse_args()

    [database_url] = read_settings("DATABASE_URL")
    try:
        latest = get_current_price(database_url, args.metal)
        history = get_price_history(database_url, args.metal)
    except psycopg.Error as error:
        sys.exit(f"Error: the database failed ({type(error).__name__}). Check DATABASE_URL.")
    if latest is None:
        sys.exit("No prices saved yet. Run save_prices.py first.")
    price, price_time, source = latest

    print(f"{args.metal} on {price_time.astimezone(INDIA):%d %b %Y, %I:%M %p} IST ({source})")
    print(f"  World market price:    {rupees(price)} per gram")
    print(f"  Estimated Indian rate: {rupees(estimate_indian_rate(price))} per gram, with import duty")

    print("\nTREND (world market price)")
    today = price_time.astimezone(timezone.utc).date()
    for window_days in WINDOWS:
        print_trend(calculate_trend(price, today, history, window_days), window_days)

    rate = estimate_indian_rate(price) if args.rate is None else args.rate
    try:
        bill = calculate_final_cost(args.grams, rate, making_percent=args.making)
    except ValueError as error:
        sys.exit(f"Error: {error}")
    print(f"\nBILL for {args.grams} g at {rupees(rate)} per gram")
    print(f"  Metal          {rupees(bill.metal):>15}")
    print(f"  Making charges {rupees(bill.making_charges):>15}  ({args.making}%)")
    print(f"  GST (3%)       {rupees(bill.gst):>15}")
    print(f"  Total          {rupees(bill.total):>15}")
    print("\nThis is an estimate. Your jeweller's rate and charges may differ.")


if __name__ == "__main__":
    # Windows can use an older text encoding that has no ₹ sign.
    sys.stdout.reconfigure(encoding="utf-8")
    main()
