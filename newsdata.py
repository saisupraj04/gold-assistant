"""Finds recent articles about things that move gold and silver prices, using NewsData.io.

API guide: https://newsdata.io/documentation
The free plan gives 200 credits a day (we use 6 each run) and news that is 12 hours old.
"""

from dataclasses import dataclass
from datetime import datetime, timezone

import requests

URL = "https://newsdata.io/api/2/news"

# One search uses one credit and finds up to 10 articles. A search can have 100 characters.
METAL_WORDS = "(gold OR silver) AND (price OR prices OR falls OR rises OR bullion) NOT (medal OR loan)"
SEARCHES = [
    {"q_in_title": METAL_WORDS, "country": "in"},
    {"q_in_title": METAL_WORDS},
    {"q_in_title": '"Federal Reserve" OR "US inflation" OR (Fed AND (rate OR rates OR inflation))'},
    {"q_in_meta": 'gold AND (Fed OR "Federal Reserve" OR inflation OR war OR yields OR "safe haven")'},
    {"q_in_title": "rupee AND (dollar OR RBI OR falls OR rises OR low OR high)", "country": "in"},
    {"q_in_meta": 'gold AND ("import duty" OR "customs duty" OR GST OR "central bank" OR tariff)'},
]


class NewsError(Exception):
    """The news service failed."""


@dataclass(frozen=True)
class Article:
    title: str
    description: str
    publisher: str
    url: str
    published_at: datetime


def fetch_articles(api_key):
    """Return recent articles, without repeats."""
    articles = {}
    for search in SEARCHES:
        for item in _search(api_key, search):
            article = _to_article(item)
            if article:
                articles.setdefault(article.url, article)
    return list(articles.values())


def link_works(url):
    """Return False if the page is gone. Some sites block programs, so other errors are fine."""
    try:
        with requests.get(url, timeout=10, stream=True) as response:
            return response.status_code not in (404, 410)
    except requests.RequestException:
        return False


def _search(api_key, search):
    try:
        response = requests.get(
            URL,
            params={"language": "en", "remove_duplicate": 1, "source_priority": "medium", **search},
            headers={"X-ACCESS-KEY": api_key},
            timeout=30,
        )
    except requests.RequestException as error:
        raise NewsError(f"Could not reach NewsData.io ({type(error).__name__}).") from None
    if response.status_code in (401, 403):
        raise NewsError("NewsData.io rejected the API key. Check NEWSDATA_API_KEY.")
    if response.status_code == 429:
        raise NewsError("The free NewsData.io limit is used up for now. Try again later.")
    if response.status_code != 200:
        raise NewsError(f"NewsData.io refused the search (error {response.status_code}).")
    try:
        return response.json()["results"] or []
    except (ValueError, KeyError, TypeError):
        raise NewsError("NewsData.io sent a reply we could not read.") from None


def _to_article(item):
    """Return an Article, or None if something we must show, such as the date, is missing."""
    title, url = item.get("title"), item.get("url")
    publisher = (item.get("source") or {}).get("name")
    try:
        published_at = datetime.fromisoformat(item.get("published_at"))
    except (TypeError, ValueError):
        return None
    # Google News only passes on other publishers' articles, so it is not the real source.
    if publisher == "Google News" or not title or not publisher or not (url or "").startswith("https://"):
        return None
    if published_at.tzinfo is None:
        published_at = published_at.replace(tzinfo=timezone.utc)
    return Article(title, (item.get("meta_description") or "")[:1000], publisher, url, published_at)
