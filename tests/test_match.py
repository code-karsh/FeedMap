import numpy as np

from pipeline.match import pair_matches


def test_pair_matches_one_to_one():
    a = {1: np.array([1.0, 0.0]), 2: np.array([0.0, 1.0]), 3: np.array([-1.0, 0.0])}
    b = {10: np.array([0.0, 1.0]), 11: np.array([0.95, 0.1])}
    got = [(x, y) for x, y, _ in pair_matches(a, b)]
    assert sorted(got) == [(1, 11), (2, 10)]  # theme 3 has no counterpart


def test_pair_matches_centering_separates_look_alike_themes():
    # Every vector shares a big common part, so raw cosine is ~0.99 for all of them.
    common = np.array([10.0, 0.0, 0.0])
    a = {1: common + [0.0, 1.0, 0.0]}
    b = {10: common + [0.0, 0.0, 1.0], 11: common + [0.0, 1.1, 0.1]}
    assert len(pair_matches(a, {10: b[10]})) == 1  # raw: a false match
    got = pair_matches(a, b, center=common)
    assert [(x, y) for x, y, _ in got] == [(1, 11)]
    assert pair_matches(a, {10: b[10]}, center=common) == []
