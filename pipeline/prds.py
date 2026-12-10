"""Build PRDs for each app's top themes, save them, draft tickets, log faithfulness."""

import os
from datetime import UTC, datetime

import numpy as np
from google.genai import errors

from pipeline.db import fetch_all, from_vector
from pipeline.graph import run_theme
from pipeline.llm import is_daily_quota, stop_reason
from pipeline.prd import COVERAGE_GROUPS, render_markdown
from pipeline.themes import PLACEHOLDER
from pipeline.tickets import draft_ticket

TOP_THEMES = 3
SAMPLE = 25
PER_LANGUAGE = 3  # slots reserved per non-English group, if it has relevant reviews
RELEVANT_PERCENTILE = 75  # "close" = nearer the theme centre than this % of its reviews


def top_themes(db, app_id: int) -> list[dict]:
    rows = (
        db.table("themes")
        .select("*")
        .eq("app_id", app_id)
        .gt("volume", 0)
        .neq("name", PLACEHOLDER)
        .eq("is_generic", False)  # vague themes (mostly type `other`) get no PRD
        .order("priority_score", desc=True)
        .limit(TOP_THEMES)
        .execute()
        .data
    )
    return rows


def sample_reviews(db, theme_id: int, n: int = SAMPLE) -> list[dict]:
    """About n reviews of the theme, nearest the centroid, with room for every language group.

    Each non-English group (Hinglish, romanized Hindi, Devanagari, other Indic) gets up to
    PER_LANGUAGE slots, but only for reviews that are `close` to the theme (nearer the centroid
    than RELEVANT_PERCENTILE percent of its members). A far-off review never takes a slot, so
    language coverage does not cost relevance. Each row carries `language` and `close`.
    """
    rows = fetch_all(
        lambda: db.table("reviews")
        .select("review_id,text,gloss_en,rating,app_version,language,embedding")
        .eq("theme_id", theme_id)
        .not_.is_("embedding", "null")
        .order("review_id")
    )
    if not rows:
        return []
    X = np.array([from_vector(r["embedding"]) for r in rows])
    dist = np.linalg.norm(X - X.mean(axis=0), axis=1)
    cutoff = np.percentile(dist, RELEVANT_PERCENTILE)
    order = [int(i) for i in np.argsort(dist)]

    chosen: list[int] = []
    for group in COVERAGE_GROUPS[1:]:  # non-English groups
        close = [i for i in order if rows[i].get("language") == group and dist[i] <= cutoff]
        chosen += close[:PER_LANGUAGE]
    chosen += [i for i in order if i not in chosen][: max(0, n - len(chosen))]
    chosen.sort(key=lambda i: dist[i])
    return [
        {k: v for k, v in rows[i].items() if k != "embedding"} | {"close": bool(dist[i] <= cutoff)}
        for i in chosen
    ]


def save_prd(db, theme: dict, result: dict) -> int:
    sections = result["sections"]
    claims = [
        {"text": c.text, "review_ids": c.review_ids} for cs in sections.values() for c in cs
    ]
    draft_total = result["draft_total"]
    row = {
        "theme_id": theme["id"],
        "markdown": render_markdown(theme, sections, result.get("coverage")),
        "claims": claims,
        # Share of the first draft's claims the verifier accepted (before any fixing).
        "faithfulness": result["draft_supported"] / draft_total if draft_total else None,
        "verified_at": datetime.now(UTC).isoformat(),
    }
    existing = db.table("prds").select("id").eq("theme_id", theme["id"]).execute().data
    if existing:
        db.table("prds").update(row).eq("id", existing[0]["id"]).execute()
        return existing[0]["id"]
    return db.table("prds").insert(row).execute().data[0]["id"]


def log_faithfulness(db, theme: dict, result: dict) -> None:
    """Raw counts for the Day 6 faithfulness eval: before and after the verifier."""
    kept = sum(len(cs) for cs in result["sections"].values())
    db.table("eval_runs").insert(
        {
            "eval_name": "prd_faithfulness",
            "metrics": {
                "theme_id": theme["id"],
                "draft_claims": result["draft_total"],
                "draft_supported": result["draft_supported"],
                "rewrite_claims": result.get("rewrite_total"),
                "rewrite_supported": result.get("rewrite_supported"),
                "final_claims": kept,
                # Language groups with a relevant review in the sample, the ones the PRD
                # cites, and the gaps (no supported citation; never forced).
                "language_coverage": result.get("coverage"),
            },
            "config": {"model": os.environ.get("GEMINI_MODEL_SMART"), "sample": SAMPLE},
        }
    ).execute()


def has_prd(db, theme_id: int) -> bool:
    return bool(db.table("prds").select("id").eq("theme_id", theme_id).execute().data)


def count_pending_prds(db) -> int:
    """Top themes (named, with reviews) that do not have a PRD yet."""
    return sum(
        not has_prd(db, t["id"])
        for app in db.table("apps").select("id").execute().data
        for t in top_themes(db, app["id"])
    )


def build_prds(db, force: bool = False, limit: int | None = None) -> int:
    """Skips themes that already have a PRD unless `force`. Writes at most `limit` PRDs per run.
    Stops when Gemini is out of daily quota or the run's time budget."""
    made = 0
    for app in db.table("apps").select("id,name").execute().data:
        for theme in top_themes(db, app["id"]):
            if not force and has_prd(db, theme["id"]):
                continue
            if limit is not None and made >= limit:
                print(f"PRD cap of {limit} per run reached; the rest waits for the next run.")
                return made
            reviews = sample_reviews(db, theme["id"])
            if not reviews:
                continue
            try:
                result = run_theme(theme, reviews)
            except errors.APIError as e:
                if is_daily_quota(e):
                    print(f"PRDs stopped ({stop_reason()}); the rest waits for the next run.")
                    return made
                print(f"PRD for '{theme['name']}' failed: Gemini error {e.code}")
                continue
            if result.get("failed"):
                why = (
                    "claims rest on too few reviews"
                    if result.get("thin_evidence")
                    else "no supported claims"
                )
                print(f"PRD for '{theme['name']}': {why}, skipped")
                continue
            prd_id = save_prd(db, theme, result)
            log_faithfulness(db, theme, result)
            draft_ticket(db, prd_id)
            made += 1
            print(f"{app['name']}: PRD for '{theme['name']}'")
    return made
