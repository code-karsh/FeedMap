"""Cost eval: estimated cost on the paid tier, in rupees per 1,000 reviews.

Nothing is billed on the free tier. This takes the tokens the pipeline really used (from
Langfuse) and prices them at Google's paid-tier list prices.

  classification  measured: classify calls, tokens per review x list price
  embedding       estimated: Langfuse does not trace embeddings, so tokens are ~4 characters
                  each, and only non-praise reviews are embedded
  themes + PRDs   measured, but reported per PRD / per theme name, not per review

Headline = classification + embedding per 1,000 scraped reviews.

  uv run python -m evals.cost             # last 7 days of traces, saves JSON + eval_runs row
  uv run python -m evals.cost --days 3 --no-save
"""

import argparse
import base64
import json
import os
import urllib.parse
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv

from pipeline.db import fetch_all
from pipeline.run_daily import get_client

LABEL = "estimated cost on the paid tier"
PRICES_SOURCE = "https://aistudio.google.com/docs/pricing (Standard, paid tier), read 2026-12-07"
USD_INR = 93.10  # open.er-api.com, 2026-12-06. Override with --usd-inr.
CHARS_PER_TOKEN = 4  # rule of thumb for the embedding estimate

# USD per 1M tokens: (input, output). Output includes thinking tokens.
PRICES = {
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-3.8-flash": (0.75, 3.75),  # through 2026-12-31
    "gemini-embedding-001": (0.15, 0.0),
}
PRICES_2027 = {"gemini-3.8-flash": (1.50, 7.50)}  # from 2027-01-01

CLASSIFY = "classify"  # the production prompt; the eval baseline ("classify-baseline") is excluded
PRD_STEPS = ("prd-write", "prd-verify", "prd-rewrite")
THEME_STEP = "theme-name"
RESULTS = Path(__file__).parent / "results"


def fetch_generations(since: datetime) -> list[dict]:
    """All Langfuse generations since `since` (v2 observations API, cursor paged)."""
    base = os.environ.get("LANGFUSE_BASE_URL", "https://cloud.langfuse.com").rstrip("/")
    pair = f"{os.environ['LANGFUSE_PUBLIC_KEY']}:{os.environ['LANGFUSE_SECRET_KEY']}"
    auth = base64.b64encode(pair.encode()).decode()
    rows, cursor = [], None
    while True:
        q = {
            "type": "GENERATION",
            "fromStartTime": since.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "limit": 1000,
            "fields": "core,basic,io,usage",
        }
        if cursor:
            q["cursor"] = cursor
        req = urllib.request.Request(
            f"{base}/api/public/v2/observations?{urllib.parse.urlencode(q)}",
            headers={"Authorization": f"Basic {auth}"},
        )
        data = json.load(urllib.request.urlopen(req, timeout=120))
        rows += data["data"]
        cursor = (data.get("meta") or {}).get("cursor")
        if not cursor:
            return rows


def tokens(obs: dict) -> tuple[int, int]:
    usage = obs.get("usageDetails") or {}
    return int(usage.get("input") or obs.get("inputUsage") or 0), int(
        usage.get("output") or obs.get("outputUsage") or 0
    )


def usd(tok_in: int, tok_out: int, price: tuple[float, float]) -> float:
    return tok_in / 1e6 * price[0] + tok_out / 1e6 * price[1]


def reviews_in(obs: dict) -> int:
    try:
        return len(json.loads(obs["input"]))
    except (KeyError, TypeError, ValueError):
        return 0


def step_totals(obs: list[dict], steps: tuple[str, ...]) -> dict:
    """Tokens and calls of successful observations for the given step names."""
    ok = [o for o in obs if o.get("name") in steps and o.get("level") != "ERROR"]
    return {
        "calls": len(ok),
        "tokens_in": sum(tokens(o)[0] for o in ok),
        "tokens_out": sum(tokens(o)[1] for o in ok),
        "reviews": sum(reviews_in(o) for o in ok),
    }


def estimate(obs, fast, smart, embed, gloss_chars_avg, embed_share, usd_inr) -> dict:
    """Pure function: observations + prices -> rupee estimates."""
    cls = step_totals(obs, (CLASSIFY,))
    prd = step_totals(obs, PRD_STEPS)
    theme = step_totals(obs, (THEME_STEP,))
    n_prds = sum(1 for o in obs if o.get("name") == "prd-write" and o.get("level") != "ERROR")

    def inr(amount_usd: float) -> float:
        return amount_usd * usd_inr

    out: dict = {"label": LABEL, "usd_inr": usd_inr}
    classify_usd = usd(cls["tokens_in"], cls["tokens_out"], PRICES[fast])
    out["classification"] = {
        **cls,
        "inr_per_1000_reviews": round(inr(classify_usd / cls["reviews"] * 1000), 2)
        if cls["reviews"]
        else None,
    }
    embed_tokens = gloss_chars_avg / CHARS_PER_TOKEN
    embed_per_review_usd = usd(embed_tokens, 0, PRICES[embed])
    out["embedding"] = {
        "avg_tokens_per_review": round(embed_tokens, 1),
        "share_of_reviews_embedded": round(embed_share, 3),
        "inr_per_1000_reviews": round(inr(embed_per_review_usd * embed_share * 1000), 2),
        "note": "estimated from text length, not measured",
    }
    for key, steps_, count in (("prd", prd, n_prds), ("theme_naming", theme, theme["calls"])):
        now = usd(steps_["tokens_in"], steps_["tokens_out"], PRICES[smart])
        later_price = PRICES_2027.get(smart, PRICES[smart])
        later = usd(steps_["tokens_in"], steps_["tokens_out"], later_price)
        out[key] = {
            **steps_,
            "items": count,
            "inr_each": round(inr(now / count), 2) if count else None,
            "inr_each_from_2027_01_01": round(inr(later / count), 2) if count else None,
        }
    headline = out["classification"]["inr_per_1000_reviews"]
    if headline is not None:
        headline += out["embedding"]["inr_per_1000_reviews"]
    out["headline_inr_per_1000_reviews"] = None if headline is None else round(headline, 2)
    return out


def embedding_inputs(db) -> tuple[float, float]:
    """(average gloss length in characters, share of all reviews that get embedded)."""
    rows = fetch_all(
        lambda: db.table("reviews").select("review_id,type,gloss_en").order("review_id")
    )
    embedded = [r for r in rows if r["type"] not in ("praise", None) and r["gloss_en"]]
    avg = sum(len(r["gloss_en"]) for r in embedded) / max(len(embedded), 1)
    return avg, len(embedded) / max(len(rows), 1)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=7, help="how many days of traces to use")
    parser.add_argument("--usd-inr", type=float, default=USD_INR)
    parser.add_argument("--no-save", action="store_true")
    args = parser.parse_args(argv)

    load_dotenv()
    fast, smart = os.environ["GEMINI_MODEL_FAST"], os.environ["GEMINI_MODEL_SMART"]
    embed = os.environ["GEMINI_EMBED_MODEL"]
    for m in (fast, smart, embed):
        if m not in PRICES:
            raise SystemExit(f"No list price for {m}. Add it to PRICES in evals/cost.py.")
    db = get_client()
    since = datetime.now(UTC) - timedelta(days=args.days)
    obs = fetch_generations(since)
    chars, share = embedding_inputs(db)
    result = estimate(obs, fast, smart, embed, chars, share, args.usd_inr)

    c = result["classification"]
    print(f"{LABEL.capitalize()} (last {args.days} days of traces, {len(obs)} Gemini calls)")
    print(f"  classification  INR {c['inr_per_1000_reviews']} per 1,000 reviews")
    e = result["embedding"]
    print(f"  embedding       INR {e['inr_per_1000_reviews']} per 1,000 reviews (estimated)")
    print(f"  TOTAL           INR {result['headline_inr_per_1000_reviews']} per 1,000 reviews")
    for key in ("prd", "theme_naming"):
        r = result[key]
        later = r["inr_each_from_2027_01_01"]
        print(f"  {key:<15} INR {r['inr_each']} each, {later} from 2027 ({r['items']} measured)")

    if not args.no_save:
        config = {
            "models": {"fast": fast, "smart": smart, "embed": embed},
            "prices_usd_per_1m": {m: PRICES[m] for m in (fast, smart, embed)},
            "prices_from_2027_01_01": PRICES_2027,
            "prices_source": PRICES_SOURCE,
            "days": args.days,
            "date": datetime.now(UTC).isoformat(timespec="seconds"),
        }
        RESULTS.mkdir(exist_ok=True)
        (RESULTS / "cost.json").write_text(
            json.dumps({"metrics": result, "config": config}, indent=2), encoding="utf-8"
        )
        db.table("eval_runs").insert(
            {"eval_name": "cost", "metrics": result, "config": config}
        ).execute()
        print("Saved to eval_runs and evals/results/cost.json")


if __name__ == "__main__":
    main()
