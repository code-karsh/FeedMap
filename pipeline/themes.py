"""Build themes per app: cluster, keep ids stable, name new themes, score priority."""

import json
import os
from datetime import UTC, datetime

import numpy as np
from google.genai import errors
from pydantic import BaseModel

from pipeline.cluster import centroids, cluster_embeddings, match_clusters
from pipeline.db import fetch_all, from_vector
from pipeline.llm import generate_json, is_daily_quota, last_invalid, stop_reason
from pipeline.priority import coverage_start, growth_14d, priority_scores

PLACEHOLDER = "Untitled"
NAME_SAMPLE = 15

NAME_SYSTEM = """You name themes in user feedback for an Indian consumer app. You get reviews \
(English glosses) that belong to one theme. Return JSON: {"name": ..., "description": ...}. \
name: 2 to 6 words, specific, about the problem or request (not "App issues"). \
description: one sentence a product manager would understand."""


class ThemeName(BaseModel):
    name: str
    description: str


GENERIC_OTHER_SHARE = 0.5  # a theme is generic when more than this share of its reviews is `other`
PRAISE_SHARE = 0.5  # ... or when more than this share of them is positive: praise, not a problem


def is_generic(types: list[str | None], sentiments: list[str | None] = ()) -> bool:
    """True for themes to hide: mostly `other` (vague, no specific problem) or mostly positive
    (praise whose type is not `praise`, e.g. a happy review about delivery, typed `service`)."""
    return (
        _share(types, "other") > GENERIC_OTHER_SHARE
        or _share(sentiments, "positive") > PRAISE_SHARE
    )


def _share(labels: list[str | None], value: str) -> float:
    known = [x for x in labels if x]
    return known.count(value) / len(known) if known else 0.0


def naming_model() -> str:
    """Smart model by default; THEME_NAME_MODEL=fast uses the fast one (smart overloaded)."""
    fast = os.environ.get("THEME_NAME_MODEL", "smart").lower() == "fast"
    return os.environ["GEMINI_MODEL_FAST" if fast else "GEMINI_MODEL_SMART"]


def name_theme(glosses: list[str], model: str | None = None) -> ThemeName | None:
    return generate_json(
        ThemeName,
        name="theme-name",
        model=model or naming_model(),
        system=NAME_SYSTEM,
        prompt=json.dumps(glosses, ensure_ascii=False),
    )


def theme_stats(rows: list[dict], now: datetime, history_start: datetime | None = None) -> dict:
    """rows: this theme's reviews (rating, severity, review_date as datetime)."""
    return {
        "volume": len(rows),
        "growth": growth_14d([r["review_date"] for r in rows], now, history_start),
        "avg_rating": sum(r["rating"] for r in rows) / len(rows),
        "avg_severity": sum(r["severity"] for r in rows) / len(rows),
    }


def _parse(r: dict) -> dict:
    return {**r, "review_date": datetime.fromisoformat(r["review_date"])}


def rebuild_app_themes(db, app: dict, now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    # Where this app's fully scraped history begins. Saved for the website's chart and notes.
    all_dates = fetch_all(
        lambda: db.table("reviews").select("review_id,review_date").eq("app_id", app["id"])
        .order("review_id")
    )
    dates = [datetime.fromisoformat(r["review_date"]) for r in all_dates]
    history_start = coverage_start(dates, now)
    db.table("apps").update({"history_start": history_start.date().isoformat()}).eq(
        "id", app["id"]
    ).execute()
    rows = [
        _parse(r)
        for r in fetch_all(
            lambda: db.table("reviews")
            .select(
                "review_id,app_id,text,rating,review_date,gloss_en,severity,type,sentiment,theme_id,embedding"
            )
            .eq("app_id", app["id"])
            .neq("type", "praise")  # themes are problems and requests, not praise
            .not_.is_("embedding", "null")
            .order("review_id")
        )
    ]
    if not rows:
        return 0
    X = np.array([from_vector(r["embedding"]) for r in rows])
    labels = cluster_embeddings(X)

    old_ids = sorted({r["theme_id"] for r in rows if r["theme_id"] is not None})
    old_labels = np.array([r["theme_id"] if r["theme_id"] is not None else -1 for r in rows])
    mapping = match_clusters(centroids(X, labels), centroids(X, old_labels))

    for label, theme_id in mapping.items():
        if theme_id is None:
            res = db.table("themes").insert({"app_id": app["id"], "name": PLACEHOLDER}).execute()
            mapping[label] = res.data[0]["id"]
    new_theme = [mapping[int(lab)] if lab != -1 else None for lab in labels]

    # Save assignments (only the columns the table requires, plus theme_id).
    keys = ("review_id", "app_id", "text", "rating", "review_date")
    for i in range(0, len(rows), 500):
        db.table("reviews").upsert(
            [
                {k: (r[k].isoformat() if k == "review_date" else r[k]) for k in keys}
                | {"theme_id": t}
                for r, t in zip(rows[i : i + 500], new_theme[i : i + 500], strict=True)
            ],
            on_conflict="review_id",
        ).execute()

    # Stats and priority, per theme.
    members: dict[int, list[int]] = {}
    for idx, t in enumerate(new_theme):
        if t is not None:
            members.setdefault(t, []).append(idx)
    theme_ids = list(members)
    stats = [theme_stats([rows[i] for i in members[t]], now, history_start) for t in theme_ids]
    for t, s, score in zip(theme_ids, stats, priority_scores(stats), strict=True):
        db.table("themes").update(
            {
                "volume": s["volume"],
                "growth_14d": s["growth"],
                "avg_rating": s["avg_rating"],
                "avg_severity": s["avg_severity"],
                "priority_score": score,
                "is_generic": is_generic(
                    [rows[i]["type"] for i in members[t]],
                    [rows[i]["sentiment"] for i in members[t]],
                ),
                "updated_at": now.isoformat(),
            }
        ).eq("id", t).execute()
    for t in set(old_ids) - set(theme_ids):  # themes that dissolved
        db.table("themes").update({"volume": 0, "priority_score": 0}).eq("id", t).execute()

    # Name only new themes, from the reviews closest to the theme's centroid.
    for t, idxs in members.items():
        current = db.table("themes").select("name").eq("id", t).execute().data[0]["name"]
        if current != PLACEHOLDER:
            continue
        c = X[idxs].mean(axis=0)
        nearest = sorted(idxs, key=lambda i: float(np.linalg.norm(X[i] - c)))[:NAME_SAMPLE]
        try:
            named = name_theme([rows[i]["gloss_en"] or rows[i]["text"] for i in nearest])
        except errors.APIError as e:
            # An unnamed theme keeps its placeholder and is named on the next run.
            if is_daily_quota(e):
                print(f"Theme naming stopped ({stop_reason()}); unnamed themes wait for next run.")
                break
            print(f"Could not name theme {t}: Gemini error {e.code}")
            continue
        if named is None:
            raw = last_invalid.get("theme-name", "")[:500]
            print(f"Could not name theme {t}: invalid model output {raw!r}")
        if named:
            db.table("themes").update(
                {"name": named.name, "description": named.description}
            ).eq("id", t).execute()
    return len(theme_ids)


def rebuild_themes(db) -> None:
    for app in db.table("apps").select("id,name").execute().data:
        print(f"{app['name']}: {rebuild_app_themes(db, app)} themes")
