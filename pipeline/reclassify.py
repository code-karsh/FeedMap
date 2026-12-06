"""Re-run the classifier on already-typed, non-praise reviews, updating only `type`.

Used after the label set changes (e.g. when `service` was added). Praise is skipped: it is
~3/4 of reviews and a pure-praise review is not a service complaint. Safe to re-run:
progress is saved, so it resumes where it stopped (delete .uvtmp/reclassify_progress.txt to
start over).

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
# Last finished review_id.
PROGRESS = Path(__file__).parent.parent / ".uvtmp" / "reclassify_progress.txt"


def _last_done() -> str:
    return PROGRESS.read_text(encoding="utf-8").strip() if PROGRESS.exists() else ""


def reclassify(db) -> Counter:
    rows = fetch_all(
        lambda: db.table("reviews")
        .select("review_id,text,rating,type")
        .neq("type", "praise")
        .not_.is_("type", "null")
        .order("review_id")
    )
    BACKUP.parent.mkdir(exist_ok=True)
    if not BACKUP.exists():  # keep the original types, not the ones from a half-finished run
        BACKUP.write_text(json.dumps({r["review_id"]: r["type"] for r in rows}), encoding="utf-8")
    # Resume: rows are ordered by review_id, so skip everything up to the saved position.
    rows = [r for r in rows if r["review_id"] > _last_done()]
    print(f"{len(rows)} reviews left to reclassify")
    contiguous = True  # the saved position only moves forward while no batch has been skipped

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
            contiguous = False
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
        if contiguous:
            PROGRESS.write_text(chunk[-1]["review_id"], encoding="utf-8")
    return changes


def main() -> None:
    load_dotenv()
    changes = reclassify(get_client())
    if _last_done() and not changes:
        print("Nothing changed in this run.")
    for k, v in changes.most_common():
        print(f"{v:5d}  {k}")
    print(f"Changed {sum(changes.values())} reviews")


if __name__ == "__main__":
    main()
