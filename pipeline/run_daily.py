"""Daily pipeline entry point: scrape, classify, embed, cluster into themes, write PRDs."""

import os
from datetime import datetime

from dotenv import load_dotenv

from pipeline.classify import classify_pending
from pipeline.embed import embed_pending
from pipeline.match import rebuild_matches
from pipeline.prds import build_prds
from pipeline.scraper import LANGS, default_since, scrape_app
from pipeline.themes import rebuild_themes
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


def main() -> None:
    load_dotenv()
    db = get_client()
    total = scrape_and_store(db)  # this read/write also keeps the free Supabase project awake
    print(f"Scraped: {total} reviews")
    limit = int(os.environ.get("CLASSIFY_LIMIT", "1000"))
    print(f"Classified: {classify_pending(db, limit)} reviews")
    print(f"Embedded: {embed_pending(db)} reviews")
    rebuild_themes(db)
    print(f"Cross-app theme matches: {rebuild_matches(db)}")
    print(f"PRDs written: {build_prds(db)}")


if __name__ == "__main__":
    main()
