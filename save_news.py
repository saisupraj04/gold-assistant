"""Find news that can move gold and silver prices, explain it simply and save it.

python save_news.py
"""

import sys

import psycopg
from google import genai

from database import get_recent_news, get_saved_urls, save_news
from gemini import GeminiError
from news_writer import write_news
from newsdata import NewsError, fetch_articles, link_works
from settings import read_settings


def main():
    news_key, gemini_key, database_url = read_settings(
        "NEWSDATA_API_KEY", "GEMINI_API_KEY", "DATABASE_URL"
    )
    try:
        found = fetch_articles(news_key)
        saved = get_saved_urls(database_url)
        new = [article for article in found if article.url not in saved]
        told = [item["title"] for item in get_recent_news(database_url, days=3, limit=30)]
        items = write_news(genai.Client(api_key=gemini_key), new, told)
        items = [item for item in items if link_works(item.article.url)]
        save_news(database_url, items)
    except (NewsError, GeminiError) as error:
        sys.exit(f"Error: {error}")
    except psycopg.Error as error:
        # The full message can contain parts of DATABASE_URL, and job logs are public.
        sys.exit(f"Error: the database failed ({type(error).__name__}). Check DATABASE_URL.")

    print(f"Found {len(found)} articles, {len(new)} of them new. Saved {len(items)}.")
    for item in items:
        article = item.article
        print(f"\n{article.title}\n  {article.publisher}, {article.published_at:%d %b %Y}")
        print(f"  [{item.topic}, {item.effect}] {item.summary}\n  {article.url}")
    print("\nNot used:")
    used = {item.article.url for item in items}
    for article in new:
        if article.url not in used:
            print(f"  {article.publisher}: {article.title}")


if __name__ == "__main__":
    # Windows can use an older text encoding that has no ₹ sign.
    sys.stdout.reconfigure(encoding="utf-8")
    main()
