import numpy as np

from pipeline.match import match_same_type_default, pair_matches


def test_pair_matches_one_to_one():
    a = {1: np.array([1.0, 0.0]), 2: np.array([0.0, 1.0]), 3: np.array([-1.0, 0.0])}
    b = {10: np.array([0.0, 1.0]), 11: np.array([0.95, 0.1])}
    got = [(x, y) for x, y, _ in pair_matches(a, b)]
    assert sorted(got) == [(1, 11), (2, 10)]  # theme 3 has no counterpart


def _unit(deg: float) -> np.ndarray:
    return np.array([np.cos(np.radians(deg)), np.sin(np.radians(deg))])


def test_pair_matches_maximizes_total_not_greedy():
    # Cosines: a1-b10 0.90 (the single best pair), a1-b11 0.89, a2-b10 0.88, a2-b11 0.15.
    # Greedy takes (a1, b10) and then (a2, b11) is too weak, so it returns one match.
    # The best total is (a1, b11) + (a2, b10) = 1.77, so both themes should match.
    a = {1: _unit(0), 2: _unit(54.2)}
    b = {10: _unit(25.8), 11: _unit(-27.1)}
    got = {(x, y) for x, y, _ in pair_matches(a, b)}
    assert got == {(1, 11), (2, 10)}


def test_pair_matches_only_pairs_same_dominant_type():
    a = {1: np.array([1.0, 0.0]), 2: np.array([0.0, 1.0])}
    b = {10: np.array([1.0, 0.05]), 11: np.array([0.0, 1.0])}
    assert {(x, y) for x, y, _ in pair_matches(a, b)} == {(1, 10), (2, 11)}
    types = {1: "bug", 2: "service", 10: "service", 11: "service"}
    # Theme 1 (bug) has no bug partner, so only the service pair is kept.
    assert {(x, y) for x, y, _ in pair_matches(a, b, types=types)} == {(2, 11)}
    # A theme with no known type never matches.
    assert pair_matches(a, b, types={}) == []


def test_pair_matches_centering_separates_look_alike_themes():
    # Every vector shares a big common part, so raw cosine is ~0.99 for all of them.
    common = np.array([10.0, 0.0, 0.0])
    a = {1: common + [0.0, 1.0, 0.0]}
    b = {10: common + [0.0, 0.0, 1.0], 11: common + [0.0, 1.1, 0.1]}
    assert len(pair_matches(a, {10: b[10]})) == 1  # raw: a false match
    got = pair_matches(a, b, center=common)
    assert [(x, y) for x, y, _ in got] == [(1, 11)]
    assert pair_matches(a, {10: b[10]}, center=common) == []


def test_same_type_rule_is_off_by_default(monkeypatch):
    monkeypatch.delenv("MATCH_SAME_TYPE", raising=False)
    assert match_same_type_default() is False
    monkeypatch.setenv("MATCH_SAME_TYPE", "1")
    assert match_same_type_default() is True
    monkeypatch.setenv("MATCH_SAME_TYPE", "0")
    assert match_same_type_default() is False


def test_verify_matches_drops_no_and_keeps_unchecked(monkeypatch):
    from pipeline import match

    monkeypatch.setattr(match, "theme_samples", lambda db, t: {"name": str(t), "reviews": []})
    verdicts = {
        (1, 10): match.MatchVerdict(same_problem=True, reason="same"),
        (2, 11): match.MatchVerdict(same_problem=False, reason="different"),
        (3, 12): None,  # the model could not answer: the match is kept
    }
    monkeypatch.setattr(
        match, "verify_match", lambda a, b: verdicts[(int(a["name"]), int(b["name"]))]
    )
    got = match.verify_matches(None, [(1, 10, 0.9), (2, 11, 0.8), (3, 12, 0.77)])
    assert got == [(1, 10, 0.9), (3, 12, 0.77)]


def test_compute_matches_puts_lower_app_id_first(monkeypatch):
    from pipeline import match

    class Q:
        def __init__(self, data):
            self.data = data

        def select(self, *_):
            return self

        def in_(self, *_):
            return self

        def execute(self):
            return self

    class DB:
        def table(self, name):
            apps = [{"id": 2, "pair_id": 1}, {"id": 1, "pair_id": 1}]  # unordered, like Postgres
            return Q(apps if name == "apps" else [{"id": 1}])

    seen = []
    monkeypatch.setattr(match, "theme_centroids", lambda db, app_id: seen.append(app_id) or {})
    monkeypatch.setattr(match, "pair_mean", lambda db, ids: None)
    match.compute_matches(DB(), same_type=False)
    assert seen == [1, 2]
