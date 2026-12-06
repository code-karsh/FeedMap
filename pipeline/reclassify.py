"""Re-run the classifier on already-typed, non-praise reviews, updating only `type`.

Used after the label set changes (e.g. when `service` was added). Praise is skipped: it is
~3/4 of reviews and a pure-praise review is not a service complaint. Safe to re-run.

  uv run python -m pipeline.reclassify
"""

import json
from collections import Counter
from pathlib import Path

from dotenv import load_dotenv
from google.genai import errors

from pipeline.classify import BATCH_SIZE, classify_reviews
from pipeline.db import fetch_all
from pipeline.llm import is_daily_quota
from pipeline.run_daily import get_client

BACKUP = Path(__file__).parent.parent / ".uvtmp" / "reclassify_backup.json"


def reclassify(db) -> Counter:
    rows = fetch_all(
        lambda: db.table("reviews")
        .select("review_id,text,rating,type")
        .neq("type", "praise")
        .not_.is_("type", "null")
        .order("review_id")
    )
    BACKUP.parent.mkdir(exist_ok=True)
    BACKUP.write_text(json.dumps({r["review_id"]: r["type"] for r in rows}), encoding="utf-8")

    changes: Counter = Counter()
    for i in range(0, len(rows), BATCH_SIZE):
        chunk = rows[i : i + BATCH_SIZE]
        try:
            new = classify_reviews(chunk)
        except errors.APIError as e:
            if is_daily_quota(e):
                print("Daily Gemini quota reached. Re-run tomorrow; finished batches are saved.")
                break
            print(f"Skipping {len(chunk)} reviews: Gemini error {e.code}")
            continue
        by_type: dict[str, list[str]] = {}
        for r in chunk:
            t = new[r["review_id"]]["type"]
            # A failed call falls back to `other`: keep the old type rather than lose it.
            if t != r["type"] and not (t == "other" and r["type"] != "other"):
                by_type.setdefault(t, []).append(r["review_id"])
                changes[f"{r['type']} -> {t}"] += 1
        for t, ids in by_type.items():
            db.table("reviews").update({"type": t}).in_("review_id", ids).execute()
    return changes


def main() -> None:
    load_dotenv()
    changes = reclassify(get_client())
    for k, v in changes.most_common():
        print(f"{v:5d}  {k}")
    print(f"Changed {sum(changes.values())} reviews")


if __name__ == "__main__":
    main()
