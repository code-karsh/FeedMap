"""Match same-topic themes across the two apps of a pair (for the compare page)."""

import numpy as np

from pipeline.cluster import match_clusters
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


def pair_matches(
    a: dict[int, np.ndarray], b: dict[int, np.ndarray]
) -> list[tuple[int, int, float]]:
    """One-to-one matches (theme in A, theme in B, similarity), best first."""
    found = match_clusters(a, b, MATCH_MIN_SIMILARITY)
    out = []
    for ta, tb in found.items():
        if tb is not None:
            sim = float(a[ta] @ b[tb] / (np.linalg.norm(a[ta]) * np.linalg.norm(b[tb])))
            out.append((ta, tb, sim))
    return sorted(out, key=lambda m: -m[2])


def rebuild_matches(db) -> int:
    apps = db.table("apps").select("id,pair_id").execute().data
    total = 0
    for pair_id in sorted({a["pair_id"] for a in apps}):
        ids = [a["id"] for a in apps if a["pair_id"] == pair_id]
        if len(ids) != 2:
            continue
        matches = pair_matches(theme_centroids(db, ids[0]), theme_centroids(db, ids[1]))
        for theme_id in [m[0] for m in matches] + [m[1] for m in matches]:
            db.table("theme_matches").delete().or_(
                f"theme_a.eq.{theme_id},theme_b.eq.{theme_id}"
            ).execute()
        if matches:
            db.table("theme_matches").insert(
                [{"theme_a": a, "theme_b": b, "similarity": s} for a, b, s in matches]
            ).execute()
        total += len(matches)
    return total
