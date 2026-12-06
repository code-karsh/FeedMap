"""Re-run the classifier on non-praise reviews saved with an older label set.

Used after the label set changes (e.g. when `service` was added). A review is done once its
`label_version` equals LABEL_VERSION, so a re-run only touches what is left and never repeats
work. Only `type` and `label_version` are updated. Praise is skipped: it is ~3/4 of reviews
and a purely positive review is not a service complaint.

Needs migration 004 (adds `label_version`). Run: uv run python -m pipeline.reclassify
"""

import json
from collections import Counter
from pathlib import Path

from dotenv import load_dotenv
from google.genai import errors
from postgrest.exceptions import APIError as DbError

from pipeline.classify import BATCH_SIZE, LABEL_VERSION, classify_reviews
from pipeline.db import fetch_all
from pipeline.llm import call_summary, is_daily_quota, start_run, stop_reason
from pipeline.run_daily import get_client

BACKUP = Path(__file__).parent.parent / ".uvtmp" / "reclassify_backup.json"


def pending_rows(db) -> list[dict]:
    """Typed, non-praise reviews not yet classified with the current label set."""
    try:
        return fetch_all(
            lambda: db.table("reviews")
            .select("review_id,text,rating,type")
            .neq("type", "praise")
            .not_.is_("type", "null")
            .or_(f"label_version.is.null,label_version.lt.{LABEL_VERSION}")
            .order("review_id")
        )
    except DbError as e:
        if "label_version" in str(e):
            raise SystemExit("Run supabase/migrations/004_label_version.sql first.") from e
        raise


def reclassify(db) -> Counter:
    rows = pending_rows(db)
    print(f"{len(rows)} reviews left to reclassify (~{-(-len(rows) // BATCH_SIZE)} Gemini calls)")
    BACKUP.parent.mkdir(exist_ok=True)
    backup = json.loads(BACKUP.read_text(encoding="utf-8")) if BACKUP.exists() else {}
    for r in rows:  # keep the ORIGINAL type of each review, not one from an earlier pass
        backup.setdefault(r["review_id"], r["type"])
    BACKUP.write_text(json.dumps(backup), encoding="utf-8")

    changes: Counter = Counter()
    for i in range(0, len(rows), BATCH_SIZE):
        chunk = rows[i : i + BATCH_SIZE]
        try:
            new = classify_reviews(chunk)
        except errors.APIError as e:
            if is_daily_quota(e):
                print(f"Stopped ({stop_reason()}). Re-run later; finished reviews are marked.")
                break
            print(f"Skipping {len(chunk)} reviews: Gemini error {e.code}")
            continue
        by_type: dict[str, list[str]] = {}
        same: list[str] = []
        for r in chunk:
            result = new[r["review_id"]]
            if result["label_version"] is None:  # Gemini failed for this review: try again later
                continue
            if result["type"] == r["type"]:
                same.append(r["review_id"])
            else:
                by_type.setdefault(result["type"], []).append(r["review_id"])
                changes[f"{r['type']} -> {result['type']}"] += 1
        for t, ids in by_type.items():
            db.table("reviews").update({"type": t, "label_version": LABEL_VERSION}).in_(
                "review_id", ids
            ).execute()
        if same:
            db.table("reviews").update({"label_version": LABEL_VERSION}).in_(
                "review_id", same
            ).execute()
    return changes


def main() -> None:
    load_dotenv()
    start_run()
    changes = reclassify(get_client())
    for k, v in changes.most_common():
        print(f"{v:5d}  {k}")
    print(f"Changed {sum(changes.values())} reviews")
    print(f"Gemini requests: {call_summary()}")


if __name__ == "__main__":
    main()
