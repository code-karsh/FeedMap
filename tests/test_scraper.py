from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from pipeline import scraper

NOW = datetime.now(UTC)


def fake(rid, days_ago, content="ok app"):
    return {
        "reviewId": rid,
        "content": content,
        "score": 4,
        "at": NOW - timedelta(days=days_ago),
        "reviewCreatedVersion": "1.0",
        "thumbsUpCount": 2,
        "userName": "SECRET NAME",
    }


def test_stops_at_since_and_drops_names():
    batch = [fake("a", 1), fake("b", 5), fake("c", 40)]
    with patch.object(scraper, "reviews", return_value=(batch, "tok")):
        out = scraper.scrape_app("pkg", "en", since=NOW - timedelta(days=10))
    assert [r["review_id"] for r in out] == ["a", "b"]
    assert all("userName" not in r and "SECRET NAME" not in str(r) for r in out)


def test_respects_max_count_and_skips_empty():
    batch = [fake("a", 1), fake("b", 1, content=""), fake("c", 1)]
    with patch.object(scraper, "reviews", return_value=(batch, None)):
        out = scraper.scrape_app("pkg", "en", since=NOW - timedelta(days=10), max_count=5)
    assert [r["review_id"] for r in out] == ["a", "c"]


def test_default_since():
    assert scraper.default_since(NOW) == NOW
    assert scraper.default_since(None) < NOW - timedelta(days=89)
