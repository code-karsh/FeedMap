"""Match same-topic themes across the two apps of a pair (for the compare page)."""

import os
from collections import Counter

import numpy as np
from scipy.optimize import linear_sum_assignment

from pipeline.cluster import _cos
from pipeline.db import fetch_all, from_vector

MATCH_MIN_SIMILARITY = 0.75


def theme_centroids(db, app_id: int) -> dict[int, np.ndarray]:
    themes = db.table("themes").select("id").eq("app_id", app_id).gt("volume", 0).execute().data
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
    themes = db.table("themes").select("id").eq("app_id", app_id).gt("volume", 0).execute().data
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
        ids = [a["id"] for a in apps if a["pair_id"] == pair_id]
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


def rebuild_matches(db, same_type: bool | None = None) -> int:
    """Recompute and store the matches. `same_type` None means use MATCH_SAME_TYPE (off)."""
    if same_type is None:
        same_type = match_same_type_default()
    total = 0
    for theme_ids, matches in compute_matches(db, same_type):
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
