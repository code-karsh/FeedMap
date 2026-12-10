"""Classifier eval: macro F1 on evals/gold_set.csv, split by language, with and without the
language layer.

  with    = the production prompt (language rules + lang_hint + Hinglish-aware instructions)
  without = the English-only baseline prompt, no language hints

Usage:
  uv run python -m evals.classifier             # full gold set, saves JSON + eval_runs row
  uv run python -m evals.classifier --slice 50  # fixed 50-review slice (used by CI), JSON only
  --min-f1 0.6 fails below a floor; --skip-on-quota turns a Gemini 429 into a warning (CI)

Macro F1 is averaged over the types that appear in the gold labels of that group, so a type
nobody labelled in a group does not count as a 0.
"""

import argparse
import csv
import json
import os
import random
from datetime import UTC, datetime
from pathlib import Path

from dotenv import load_dotenv
from google.genai import errors
from sklearn.metrics import accuracy_score, f1_score

from pipeline.classify import BATCH_SIZE, classify_reviews
from pipeline.db import fetch_all
from pipeline.llm import call_summary, start_run
from pipeline.run_daily import get_client

GOLD = Path(__file__).parent / "gold_set.csv"
RESULTS = Path(__file__).parent / "results"
SLICE_SEED = 42


def load_gold(slice_size: int | None) -> list[dict]:
    with GOLD.open(encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["type_true"].strip()]
    if slice_size:
        rows = sorted(rows, key=lambda r: r["review_id"])
        rows = random.Random(SLICE_SEED).sample(rows, slice_size)
    return rows


def add_ratings(db, rows: list[dict]) -> None:
    """The classifier prompt includes the star rating, so read it from the reviews table."""
    ids = {r["review_id"] for r in rows}
    stored = fetch_all(lambda: db.table("reviews").select("review_id,rating").order("review_id"))
    ratings = {r["review_id"]: r["rating"] for r in stored if r["review_id"] in ids}
    for r in rows:
        r["rating"] = ratings.get(r["review_id"], 3)


def predict(rows: list[dict], baseline: bool) -> dict[str, str]:
    preds: dict[str, str] = {}
    for i in range(0, len(rows), BATCH_SIZE):
        chunk = [
            {"review_id": r["review_id"], "text": r["text"], "rating": r["rating"]}
            for r in rows[i : i + BATCH_SIZE]
        ]
        preds |= {rid: v["type"] for rid, v in classify_reviews(chunk, baseline=baseline).items()}
    return preds


def score(rows: list[dict], preds: dict[str, str]) -> dict:
    y_true = [r["type_true"] for r in rows]
    y_pred = [preds[r["review_id"]] for r in rows]
    return {
        "n": len(rows),
        "macro_f1": round(f1_score(y_true, y_pred, labels=sorted(set(y_true)), average="macro",
                                   zero_division=0), 3),
        "accuracy": round(accuracy_score(y_true, y_pred), 3),
    }


def confusion(rows: list[dict], preds: dict[str, str]) -> dict[str, dict[str, int]]:
    """{gold type: {predicted type: count}}."""
    out: dict[str, dict[str, int]] = {}
    for r in rows:
        cell = out.setdefault(r["type_true"], {})
        cell[preds[r["review_id"]]] = cell.get(preds[r["review_id"]], 0) + 1
    return out


def evaluate(rows: list[dict], preds: dict[str, str]) -> dict:
    out = {"overall": score(rows, preds), "by_language": {}, "confusion": confusion(rows, preds)}
    for lang in sorted({r["language_true"] for r in rows}):
        out["by_language"][lang] = score([r for r in rows if r["language_true"] == lang], preds)
    return out


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--slice", type=int, default=None, help="evaluate a fixed N-review slice")
    parser.add_argument(
        "--min-f1", type=float, default=None,
        help="exit with an error if overall macro F1 with the language layer is below this",
    )
    parser.add_argument(
        "--skip-on-quota", action="store_true",
        help="on a Gemini quota or rate-limit error, print a warning and exit 0 (for CI)",
    )
    args = parser.parse_args(argv)

    load_dotenv()
    start_run()
    db = get_client()
    rows = load_gold(args.slice)
    add_ratings(db, rows)

    model = os.environ["GEMINI_MODEL_FAST"]
    try:
        result = {
            "with_language_layer": evaluate(rows, predict(rows, baseline=False)),
            "english_only_baseline": evaluate(rows, predict(rows, baseline=True)),
        }
    except errors.APIError as e:
        if args.skip_on_quota and e.code == 429:
            # GitHub turns this line into a warning annotation on the run.
            print(f"::warning title=Classifier eval skipped::Gemini quota or rate limit (429): {e}")
            return
        raise
    config = {
        "model": model,
        "gold_reviews": len(rows),
        "slice": args.slice,
        "date": datetime.now(UTC).isoformat(timespec="seconds"),
    }

    def metrics(name: str, group: str) -> dict:
        r = result[name]
        return r["overall"] if group == "overall" else r["by_language"][group]

    print(f"{'group':<14}{'n':>5}{'with layer':>12}{'baseline':>10}")
    for group in ["overall", *result["with_language_layer"]["by_language"]]:
        w, b = metrics("with_language_layer", group), metrics("english_only_baseline", group)
        print(f"{group:<14}{w['n']:>5}{w['macro_f1']:>12}{b['macro_f1']:>10}")

    print(f"Gemini requests: {call_summary()}")
    RESULTS.mkdir(exist_ok=True)
    name = f"classifier_slice{args.slice}.json" if args.slice else "classifier.json"
    (RESULTS / name).write_text(
        json.dumps({"metrics": result, "config": config}, indent=2), encoding="utf-8"
    )
    if not args.slice:
        db.table("eval_runs").insert(
            {"eval_name": "classifier", "metrics": result, "config": config}
        ).execute()
        print("Saved to eval_runs and evals/results/")
    overall_f1 = result["with_language_layer"]["overall"]["macro_f1"]
    if args.min_f1 is not None and overall_f1 < args.min_f1:
        raise SystemExit(f"Overall macro F1 {overall_f1} is below the floor {args.min_f1}")


if __name__ == "__main__":
    main()
