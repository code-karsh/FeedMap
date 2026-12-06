from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from pipeline.cluster import centroids, cluster_embeddings, match_clusters
from pipeline.themes import theme_stats


def test_cluster_finds_two_blobs():
    rng = np.random.default_rng(0)
    a = rng.normal([1, 0, 0, 0], 0.05, (60, 4))
    b = rng.normal([0, 1, 0, 0], 0.05, (60, 4))
    labels = cluster_embeddings(np.vstack([a, b]))
    assert len(set(labels[:60]) - {-1}) == 1 and len(set(labels[60:]) - {-1}) == 1
    assert set(labels[:60]) != set(labels[60:])


def test_too_few_reviews_is_all_noise():
    assert set(cluster_embeddings(np.ones((5, 3)))) == {-1}


def test_match_keeps_ids_and_creates_new():
    old = {7: np.array([1.0, 0.0]), 9: np.array([0.0, 1.0])}
    new = {0: np.array([0.0, 1.0]), 1: np.array([0.99, 0.1]), 2: np.array([-1.0, 0.0])}
    assert match_clusters(new, old) == {0: 9, 1: 7, 2: None}


def test_centroids_skip_noise():
    X = np.array([[1.0, 0], [3.0, 0], [9.0, 9.0]])
    c = centroids(X, np.array([0, 0, -1]))
    assert list(c) == [0] and c[0].tolist() == [2.0, 0.0]


def test_theme_stats():
    now = datetime(2026, 1, 31, tzinfo=UTC)
    rows = [
        {"rating": 1, "severity": 3, "review_date": now - timedelta(days=1)},
        {"rating": 3, "severity": 1, "review_date": now - timedelta(days=20)},
    ]
    s = theme_stats(rows, now)
    assert s["volume"] == 2 and s["avg_rating"] == 2 and s["avg_severity"] == 2
    assert s["growth"] == pytest.approx(0.0)  # 1 recent, 1 previous
