"""Write a blank labelling sheet for the gold set.

The stored model tags are used only to choose WHICH reviews to sample (per language group,
with enough non-praise). They are not written to the sheet, so labelling is not anchored.
Fill in `language_true` and `type_true`, then save the result as evals/gold_set.csv.
"""

import csv
import random
from pathlib import Path

from dotenv import load_dotenv

from pipeline.db import fetch_all
from pipeline.run_daily import get_client

SEED = 42
GROUP_SIZES = {"en": 50, "hinglish": 60, "hi_latn": 50, "hi_deva": 50, "other_indic": 40}
NON_PRAISE_SHARE = 0.4  # praise is ~3/4 of all reviews; a random sample would be too easy
OUT = Path(__file__).parent / "gold_template.csv"


def main() -> None:
    load_dotenv()
    db = get_client()
    rows = fetch_all(
        lambda: db.table("reviews").select("review_id,text,language,type").order("review_id")
    )
    rng = random.Random(SEED)
    picked: list[dict] = []
    seen_text: set[str] = set()
    for lang, size in GROUP_SIZES.items():
        pool = [r for r in rows if r["language"] == lang and len(r["text"].strip()) >= 3]
        rng.shuffle(pool)
        non_praise = [r for r in pool if r["type"] != "praise"]
        praise = [r for r in pool if r["type"] == "praise"]
        chosen = non_praise[: int(size * NON_PRAISE_SHARE)]
        chosen += (praise + non_praise[len(chosen) :])[: size - len(chosen)]
        added = 0
        for r in chosen:
            key = r["text"].strip().lower()
            if key not in seen_text:  # skip duplicate texts
                seen_text.add(key)
                picked.append(r)
                added += 1
        print(f"{lang}: {added} reviews ({len(non_praise)} non-praise available)")
    rng.shuffle(picked)  # mixed order so the language is not obvious from position
    with OUT.open("w", newline="", encoding="utf-8-sig") as f:  # BOM so Excel shows Hindi
        w = csv.writer(f)
        w.writerow(["review_id", "text", "language_true", "type_true"])
        for r in picked:
            w.writerow([r["review_id"], r["text"], "", ""])
    print(f"Wrote {len(picked)} rows to {OUT}")


if __name__ == "__main__":
    main()
