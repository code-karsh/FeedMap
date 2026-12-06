"""Cluster review embeddings into themes (UMAP, then HDBSCAN)."""

import hdbscan
import numpy as np
import umap

MATCH_THRESHOLD = 0.8  # min cosine similarity to keep an existing theme's id


def cluster_embeddings(X: np.ndarray) -> np.ndarray:
    """Return a label per row; -1 means noise (no theme)."""
    n = len(X)
    if n < 20:
        return np.full(n, -1)
    reduced = umap.UMAP(
        n_components=5, n_neighbors=min(15, n - 1), metric="cosine", random_state=42
    ).fit_transform(X)
    return hdbscan.HDBSCAN(min_cluster_size=max(10, int(n * 0.01))).fit_predict(reduced)


def centroids(X: np.ndarray, labels: np.ndarray) -> dict[int, np.ndarray]:
    return {int(k): X[labels == k].mean(axis=0) for k in set(labels.tolist()) if k != -1}


def _cos(a: np.ndarray, b: np.ndarray) -> float:
    return float(a @ b / ((np.linalg.norm(a) * np.linalg.norm(b)) or 1.0))


def match_clusters(
    new: dict[int, np.ndarray], old: dict[int, np.ndarray], threshold: float = MATCH_THRESHOLD
) -> dict[int, int | None]:
    """Map each new cluster label to an existing theme id (or None = new theme).

    Greedy by highest similarity, each old theme used at most once, so theme ids stay
    stable between daily runs.
    """
    pairs = sorted(
        ((_cos(c, o), label, tid) for label, c in new.items() for tid, o in old.items()),
        reverse=True,
    )
    out: dict[int, int | None] = {label: None for label in new}
    used: set[int] = set()
    for sim, label, tid in pairs:
        if sim < threshold:
            break
        if out[label] is None and tid not in used:
            out[label] = tid
            used.add(tid)
    return out
