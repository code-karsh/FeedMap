"""Daily pipeline entry point: scrape, classify, embed, cluster into themes, write PRDs."""

import os
import time
from datetime import datetime

from dotenv import load_dotenv

from pipeline.classify import classify_pending
from pipeline.embed import DAILY_CAP, embed_pending
from pipeline.llm import call_summary, start_run, stop_reason
from pipeline.match import rebuild_matches
from pipeline.prds import build_prds, count_pending_prds
from pipeline.scraper import LANGS, default_since, scrape_app
from pipeline.themes import PLACEHOLDER, rebuild_themes
from supabase import Client, create_client


def get_client() -> Client:
    return create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SECRET_KEY"])


def last_review_date(db: Client, app_id: int) -> datetime | None:
    res = (
        db.table("reviews")
        .select("review_date")
        .eq("app_id", app_id)
        .order("review_date", desc=True)
        .limit(1)
        .execute()
    )
    return datetime.fromisoformat(res.data[0]["review_date"]) if res.data else None


def scrape_and_store(db: Client) -> int:
    total = 0
    for app in db.table("apps").select("id,package_id,name").execute().data:
        since = default_since(last_review_date(db, app["id"]))
        rows: dict[str, dict] = {}  # de-dupe by review_id across languages
        for lang in LANGS:
            for r in scrape_app(app["package_id"], lang, since):
                rows[r["review_id"]] = {**r, "app_id": app["id"]}
        # upsert in chunks; existing reviews keep their language-layer columns
        batch = list(rows.values())
        for i in range(0, len(batch), 500):
            db.table("reviews").upsert(batch[i : i + 500], on_conflict="review_id").execute()
        print(f"{app['name']}: {len(batch)} reviews")
        total += len(batch)
    return total


def count(query) -> int:
    return query.limit(1).execute().count


def log_backlog(db) -> None:
    """Say what is still undone. Nothing is stored: each stage finds its own leftovers next run."""
    reviews = db.table("reviews").select("review_id", count="exact")
    left = {
        "unclassified reviews": count(reviews.is_("type", "null")),
        "reviews without an embedding": count(
            db.table("reviews")
            .select("review_id", count="exact")
            .is_("embedding", "null")
            .not_.is_("gloss_en", "null")
            .neq("type", "praise")
        ),
        "unnamed themes": count(
            db.table("themes").select("id", count="exact").eq("name", PLACEHOLDER).gt("volume", 0)
        ),
        "top themes without a PRD": count_pending_prds(db),
    }
    why = f" (Gemini stopped: {stop_reason()})" if stop_reason() else ""
    print(f"Left for the next run{why}:")
    for what, n in left.items():
        print(f"  {n} {what}")


def main() -> None:
    load_dotenv()
    started = time.monotonic()
    # The job times out at 30 minutes. Stop calling Gemini at 25 so the run ends cleanly.
    start_run(float(os.environ.get("RUN_BUDGET_MINUTES", "25")) * 60)
    classify_cap = int(os.environ.get("CLASSIFY_LIMIT", "1000"))
    embed_cap = min(int(os.environ.get("EMBED_LIMIT", DAILY_CAP)), DAILY_CAP)
    prd_cap = int(os.environ.get("PRD_LIMIT", "4"))
    print(f"Caps per run: {classify_cap} classify, {embed_cap} embed, {prd_cap} PRDs")

    def stage(name: str) -> None:
        print(f"[{(time.monotonic() - started) / 60:4.1f} min] {name}")

    db = get_client()
    stage("scrape")
    total = scrape_and_store(db)  # this read/write also keeps the free Supabase project awake
    print(f"Scraped: {total} reviews")
    # Priority order: classify, embed, themes, PRDs. Each stage works on what the one before
    # finished, and each stops quietly when Gemini is out of quota.
    stage("classify")
    print(f"Classified: {classify_pending(db, classify_cap)} reviews")
    stage("embed")
    print(f"Embedded: {embed_pending(db, embed_cap)} reviews")
    stage("themes")
    rebuild_themes(db)
    print(f"Cross-app theme matches: {rebuild_matches(db)}")
    stage("PRDs")
    print(f"PRDs written: {build_prds(db, limit=prd_cap)}")
    stage("done")
    print(f"Gemini requests: {call_summary()} (free tier: 500 a day per model)")
    log_backlog(db)


if __name__ == "__main__":
    main()
