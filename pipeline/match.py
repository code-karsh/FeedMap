"""Match same-topic themes across the two apps of a pair (for the compare page)."""

import json
import os
from collections import Counter

import numpy as np
from google.genai import errors
from pydantic import BaseModel
from scipy.optimize import linear_sum_assignment

from pipeline.cluster import _cos
from pipeline.db import fetch_all, from_vector
from pipeline.llm import generate_json

MATCH_MIN_SIMILARITY = 0.75
VERIFY_SAMPLES = 3

VERIFY_SYSTEM = (
    "You compare two themes of user feedback from two competing apps. Each theme has a name "
    "and sample reviews (English glosses). Decide whether both themes describe the same user "
    "problem or request, such that a product manager would put them in one row of a "
    "comparison table. Similar wording about different problems is a no. "
    'Return JSON: {"same_problem": true or false, "reason": "one short sentence"}.'
)


class MatchVerdict(BaseModel):
    same_problem: bool
    reason: str


def theme_centroids(db, app_id: int) -> dict[int, np.ndarray]:
    themes = (
        db.table("themes").select("id").eq("app_id", app_id).gt("volume", 0)
        .eq("is_generic", False).execute().data
    )
    out = {}
    for t in themes:
        rows = fetch_all(
            lambda t=t: db.table("reviews")
            .select("review_id,embedding")
            .eq("theme_id", t["id"])
            .not_.is_("embedding", "null")
            .order("review_id")
        )
        if rows:
            out[t["id"]] = np.mean([from_vector(r["embedding"]) for r in rows], axis=0)
    return out


def theme_types(db, app_id: int) -> dict[int, str]:
    """Dominant review type of each theme (ties go to the alphabetically first type)."""
    themes = (
        db.table("themes").select("id").eq("app_id", app_id).gt("volume", 0)
        .eq("is_generic", False).execute().data
    )
    out = {}
    for t in themes:
        rows = fetch_all(
            lambda t=t: db.table("reviews")
            .select("review_id,type")
            .eq("theme_id", t["id"])
            .not_.is_("type", "null")
            .order("review_id")
        )
        counts = Counter(r["type"] for r in rows)
        if counts:
            out[t["id"]] = min(counts, key=lambda k: (-counts[k], k))
    return out


def pair_mean(db, app_ids: list[int]) -> np.ndarray | None:
    """Mean embedding of every embedded review of the pair's apps.

    Gemini embeddings of Indian-language app complaints are all alike (raw centroid
    cosine is 0.82 to 0.98 even for unrelated themes), so we subtract this mean before
    comparing. Only what is specific to a theme is left.
    """
    vecs = []
    for app_id in app_ids:
        rows = fetch_all(
            lambda app_id=app_id: db.table("reviews")
            .select("review_id,embedding")
            .eq("app_id", app_id)
            .not_.is_("embedding", "null")
            .order("review_id")
        )
        vecs += [from_vector(r["embedding"]) for r in rows]
    return np.mean(vecs, axis=0) if vecs else None


def pair_matches(
    a: dict[int, np.ndarray],
    b: dict[int, np.ndarray],
    center: np.ndarray | None = None,
    types: dict[int, str] | None = None,
) -> list[tuple[int, int, float]]:
    """One-to-one matches (theme in A, theme in B, similarity), best first.

    `center` is subtracted from every centroid first (see pair_mean).
    `types` maps theme id to its dominant review type; if given, only themes of the same
    type can pair (a bug theme never matches a service theme).
    """
    if center is not None:
        a = {k: v - center for k, v in a.items()}
        b = {k: v - center for k, v in b.items()}
    if not a or not b:
        return []
    ids_a, ids_b = list(a), list(b)
    sims = np.array([[_cos(a[x], b[y]) for y in ids_b] for x in ids_a])
    if types is not None:
        for i, x in enumerate(ids_a):
            for j, y in enumerate(ids_b):
                if types.get(x) is None or types.get(x) != types.get(y):
                    sims[i, j] = -1.0  # below the threshold, so it can never be kept
    # Hungarian algorithm: the one-to-one pairing with the highest total similarity.
    # (Greedy best-first can take a slightly better pair that wrecks two better ones.)
    rows, cols = linear_sum_assignment(sims, maximize=True)
    out = [
        (ids_a[i], ids_b[j], float(sims[i, j]))
        for i, j in zip(rows, cols, strict=True)
        if sims[i, j] >= MATCH_MIN_SIMILARITY
    ]
    return sorted(out, key=lambda m: -m[2])


def match_same_type_default() -> bool:
    """Same-type rule switch: env MATCH_SAME_TYPE=1 turns it on. Off by default."""
    return os.environ.get("MATCH_SAME_TYPE", "").strip().lower() in ("1", "true", "yes")


def compute_matches(db, same_type: bool) -> list[tuple[list[int], list[tuple[int, int, float]]]]:
    """For each app pair: (its theme ids, its matches). Reads only, writes nothing."""
    apps = db.table("apps").select("id,pair_id").execute().data
    out = []
    for pair_id in sorted({a["pair_id"] for a in apps}):
        # Sorted: the website expects theme_a to belong to the pair's first (lower id) app.
        ids = sorted(a["id"] for a in apps if a["pair_id"] == pair_id)
        if len(ids) != 2:
            continue
        types = {**theme_types(db, ids[0]), **theme_types(db, ids[1])} if same_type else None
        matches = pair_matches(
            theme_centroids(db, ids[0]), theme_centroids(db, ids[1]), pair_mean(db, ids), types
        )
        theme_ids = [
            t["id"] for t in db.table("themes").select("id").in_("app_id", ids).execute().data
        ]
        out.append((theme_ids, matches))
    return out


def theme_samples(db, theme_id: int, n: int = VERIFY_SAMPLES) -> dict:
    """A theme's name and the n reviews closest to its centroid (English glosses)."""
    name = db.table("themes").select("name").eq("id", theme_id).execute().data[0]["name"]
    rows = fetch_all(
        lambda: db.table("reviews")
        .select("review_id,text,gloss_en,embedding")
        .eq("theme_id", theme_id)
        .not_.is_("embedding", "null")
        .order("review_id")
    )
    vecs = np.array([from_vector(r["embedding"]) for r in rows])
    centre = vecs.mean(axis=0)
    order = sorted(range(len(rows)), key=lambda i: float(np.linalg.norm(vecs[i] - centre)))[:n]
    return {"name": name, "reviews": [rows[i]["gloss_en"] or rows[i]["text"] for i in order]}


def verify_match(a: dict, b: dict) -> MatchVerdict | None:
    """Ask the fast model whether two themes are the same user problem. None if it can't say."""
    try:
        return generate_json(
            MatchVerdict,
            name="match-verify",
            model=os.environ["GEMINI_MODEL_FAST"],
            system=VERIFY_SYSTEM,
            prompt=json.dumps({"theme_1": a, "theme_2": b}, ensure_ascii=False),
        )
    except errors.APIError as e:
        print(f"Match check failed (Gemini error {e.code}); keeping the match unchecked.")
        return None


def verify_matches(db, matches: list[tuple[int, int, float]]) -> list[tuple[int, int, float]]:
    """Drop matches the model says are different problems. A match it can't check is kept."""
    kept = []
    for a, b, sim in matches:
        verdict = verify_match(theme_samples(db, a), theme_samples(db, b))
        if verdict is not None and not verdict.same_problem:
            print(f"Dropped match {a} <-> {b} ({sim:.3f}): {verdict.reason}")
            continue
        kept.append((a, b, sim))
    return kept


def rebuild_matches(db, same_type: bool | None = None, verify: bool = True) -> int:
    """Recompute and store the matches. `same_type` None means use MATCH_SAME_TYPE (off).

    With `verify`, each match is checked by the fast model and 'different problem' ones drop.
    """
    if same_type is None:
        same_type = match_same_type_default()
    total = 0
    for theme_ids, matches in compute_matches(db, same_type):
        if verify:
            matches = verify_matches(db, matches)
        # Clear every old match of this pair's themes, so a match that no longer holds goes away.
        for theme_id in theme_ids:
            db.table("theme_matches").delete().or_(
                f"theme_a.eq.{theme_id},theme_b.eq.{theme_id}"
            ).execute()
        if matches:
            db.table("theme_matches").insert(
                [{"theme_a": a, "theme_b": b, "similarity": s} for a, b, s in matches]
            ).execute()
        total += len(matches)
    return total
