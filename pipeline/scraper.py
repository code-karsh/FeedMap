"""Fetch Play Store reviews. No reviewer names are kept."""

from datetime import UTC, datetime, timedelta

from google_play_scraper import Sort, reviews

LANGS = ("en", "hi")
COUNTRY = "in"
PAGE_SIZE = 200
FIRST_RUN_DAYS = 90
MAX_PER_APP_LANG = 3000


def scrape_app(
    package_id: str,
    lang: str,
    since: datetime,
    max_count: int = MAX_PER_APP_LANG,
) -> list[dict]:
    """Newest-first reviews for one app and language, stopping at `since` or `max_count`."""
    out: list[dict] = []
    token = None
    while len(out) < max_count:
        batch, token = reviews(
            package_id,
            lang=lang,
            country=COUNTRY,
            sort=Sort.NEWEST,
            count=min(PAGE_SIZE, max_count - len(out)),
            continuation_token=token,
        )
        for r in batch:
            date = r["at"].replace(tzinfo=UTC) if r["at"].tzinfo is None else r["at"]
            if date < since:
                return out
            if not r.get("content"):
                continue
            out.append(
                {
                    "review_id": r["reviewId"],
                    "text": r["content"],
                    "rating": r["score"],
                    "review_date": date.isoformat(),
                    "app_version": r.get("reviewCreatedVersion"),
                    "thumbs_up": r.get("thumbsUpCount", 0),
                }
            )
        if token is None or not batch:
            break
    return out


def default_since(last_review_date: datetime | None) -> datetime:
    """First run: last 90 days. Later runs: from the newest stored review."""
    if last_review_date is not None:
        return last_review_date
    return datetime.now(UTC) - timedelta(days=FIRST_RUN_DAYS)
