"""Fetch the latest prices and save them.

python save_prices.py              save the latest prices
python save_prices.py --backfill   also save the last 30 days (run this once)
"""

import argparse
import sys
from zoneinfo import ZoneInfo

import psycopg

from database import save_prices
from metalcharts import PriceError, fetch_daily_prices, fetch_live_prices
from settings import read_settings

INDIA = ZoneInfo("Asia/Kolkata")


def main():
    parser = argparse.ArgumentParser(description="Save gold and silver prices.")
    parser.add_argument("--backfill", action="store_true", help="also save the last 30 days")
    args = parser.parse_args()

    api_key, database_url = read_settings("METALCHARTS_API_KEY", "DATABASE_URL")

    try:
        live = fetch_live_prices(api_key)
        save_prices(database_url, live)
        for price in live:
            when = price.price_time.astimezone(INDIA).strftime("%d %b %Y, %I:%M %p IST")
            print(f"Saved {price.metal}: ₹{price.price_per_gram:,.2f} per gram ({when})")
        if args.backfill:
            daily = fetch_daily_prices(api_key, live)
            save_prices(database_url, daily)
            print(f"Saved {len(daily)} past daily prices.")
    except PriceError as error:
        sys.exit(f"Error: {error}")
    except psycopg.Error as error:
        # The full message can contain parts of DATABASE_URL, and job logs are public.
        sys.exit(f"Error: the database failed ({type(error).__name__}). Check DATABASE_URL.")


if __name__ == "__main__":
    # Windows can use an older text encoding that has no ₹ sign.
    sys.stdout.reconfigure(encoding="utf-8")
    main()
