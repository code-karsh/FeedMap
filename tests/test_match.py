import numpy as np

from pipeline.match import pair_matches


def test_pair_matches_one_to_one():
    a = {1: np.array([1.0, 0.0]), 2: np.array([0.0, 1.0]), 3: np.array([-1.0, 0.0])}
    b = {10: np.array([0.0, 1.0]), 11: np.array([0.95, 0.1])}
    got = [(x, y) for x, y, _ in pair_matches(a, b)]
    assert sorted(got) == [(1, 11), (2, 10)]  # theme 3 has no counterpart
