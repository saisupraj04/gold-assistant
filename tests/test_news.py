"""Tests news fetching and checking with prepared replies, so no key or internet is needed."""

import json
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
import requests

import newsdata
from gemini import GeminiError
from news_writer import write_news
from newsdata import SEARCHES, Article, NewsError, fetch_articles, link_works

ARTICLE = {
    "title": "Rupee falls to 97.20",
    "meta_description": "The rupee fell 0.4% against the dollar.",
    "url": "https://news.example/rupee",
    "published_at": "2026-12-23T06:00:00Z",
    "source": {"name": "Example News", "url": "https://news.example"},
}


def reply(body, status=200):
    response = requests.Response()
    response.status_code = status
    response._content = (body if isinstance(body, str) else json.dumps(body)).encode()
    response._content_consumed = True
    return response


@pytest.fixture
def api(monkeypatch):
    """Make every search return the same prepared reply, and record each call."""
    state = SimpleNamespace(reply=None, calls=[])

    def fake_get(url, **options):
        state.calls.append((url, options))
        if isinstance(state.reply, Exception):
            raise state.reply
        return state.reply

    monkeypatch.setattr(newsdata.requests, "get", fake_get)
    return state


def test_searches_fit_the_free_plan():
    for search in SEARCHES:
        for name, value in search.items():
            assert not name.startswith("q") or len(value) <= 100


def test_fetch_articles(api):
    api.reply = reply({"status": "success", "results": [ARTICLE]})
    assert fetch_articles("my-key") == [  # found by every search, but kept once
        Article(
            "Rupee falls to 97.20",
            "The rupee fell 0.4% against the dollar.",
            "Example News",
            "https://news.example/rupee",
            datetime(2026, 12, 23, 6, tzinfo=timezone.utc),
        )
    ]
    assert len(api.calls) == len(SEARCHES)
    assert all("my-key" not in str(options["params"]) for _, options in api.calls)


@pytest.mark.parametrize(
    "change",
    [
        {"title": None},
        {"url": None},
        {"url": "javascript:alert(1)"},
        {"source": None},
        {"source": {"name": "Google News"}},
        {"published_at": None},
        {"published_at": "yesterday"},
    ],
)
def test_articles_with_missing_facts_are_left_out(api, change):
    api.reply = reply({"results": [{**ARTICLE, **change}]})
    assert fetch_articles("my-key") == []


@pytest.mark.parametrize(
    "result",
    [reply({}, 401), reply({}, 429), reply({}, 500), reply("oops"), requests.ConnectionError("my-key")],
)
def test_news_errors_do_not_show_the_key(api, result):
    api.reply = result
    with pytest.raises(NewsError) as caught:
        fetch_articles("my-key")
    assert "my-key" not in str(caught.value)


@pytest.mark.parametrize("status, works", [(200, True), (403, True), (404, False), (410, False)])
def test_link_works(api, status, works):
    api.reply = reply("", status)
    assert link_works("https://news.example") is works


def test_link_to_a_site_that_does_not_exist(api):
    api.reply = requests.ConnectionError()
    assert not link_works("https://gone.example")


ARTICLES = [
    Article("Rupee falls to 97.20", "It fell 0.4%.", "A", "https://a.example", None),
    Article("Fed raises rates", "", "B", "https://b.example", None),
]
GOOD = {
    "article": 0,
    "topic": "rupee_dollar",
    "effect": "may_raise_prices",
    "summary": "The rupee fell 0.4%. This can make gold cost more in India.",
}


def write(*choices):
    """Run write_news with these choices as Gemini's reply."""
    client = SimpleNamespace(sent=None)

    def create(**request):
        client.sent = request
        return SimpleNamespace(output_text=json.dumps({"items": choices}))

    client.interactions = SimpleNamespace(create=create)
    return write_news(client, ARTICLES, ["Old story"]), client.sent


def test_write_news():
    [item], sent = write(GOOD)
    assert item.article is ARTICLES[0]  # the link and publisher are the originals
    assert item.summary == GOOD["summary"]
    assert "tools" not in sent
    assert "a.example" not in sent["input"]
    assert json.loads(sent["input"])["already_explained"] == ["Old story"]


@pytest.mark.parametrize(
    "change",
    [
        {"article": 7},
        {"article": -1},
        {"article": "0"},
        {"topic": "cricket"},
        {"effect": "buy_now"},
        {"summary": ""},
        {"summary": "Visit www.cheap-gold.example today."},
        {"summary": "The rupee fell 0.5%."},  # the article says 0.4%
        {"summary": "word " * 200},
        {"summary": None},
    ],
)
def test_wrong_items_are_dropped(change):
    items, _ = write({**GOOD, **change})
    assert items == []


def test_one_article_is_used_once():
    items, _ = write(GOOD, GOOD)
    assert len(items) == 1


def test_no_articles_means_no_request():
    assert write_news(None, []) == []


def test_unreadable_reply_is_an_error():
    client = SimpleNamespace(
        interactions=SimpleNamespace(create=lambda **request: SimpleNamespace(output_text="Hi"))
    )
    with pytest.raises(GeminiError):
        write_news(client, ARTICLES)
