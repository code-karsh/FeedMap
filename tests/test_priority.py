from datetime import UTC, datetime, timedelta

import pytest

from pipeline.priority import growth_14d, priority_scores

NOW = datetime(2026, 1, 31, tzinfo=UTC)


def test_growth():
    recent = [NOW - timedelta(days=d) for d in (1, 2, 3, 4)]
    prev = [NOW - timedelta(days=d) for d in (15, 20)]
    assert growth_14d(recent + prev, NOW) == pytest.approx(1.0)  # (4-2)/2
    assert growth_14d(recent, NOW) == 4  # no previous: divide by 1


def test_formula_exact():
    stats = [
        {"volume": 100, "growth": 2.0, "avg_rating": 1.0, "avg_severity": 3.0},
        {"volume": 50, "growth": 0.0, "avg_rating": 5.0, "avg_severity": 1.0},
    ]
    top, low = priority_scores(stats)
    assert top == pytest.approx(0.40 * 1 + 0.25 * 1 + 0.20 * 1 + 0.15 * 1)
    assert low == pytest.approx(0.40 * 0.5)


def test_single_theme_and_empty():
    one = [{"volume": 7, "growth": 3.0, "avg_rating": 3.0, "avg_severity": 2.0}]
    assert priority_scores(one) == [pytest.approx(0.40 + 0 + 0.10 + 0.075)]
    assert priority_scores([]) == []


def _weekly(counts):  # counts[0] = last 7 days, counts[1] = the week before, ...
    out = []
    for week, n in enumerate(counts):
        out += [NOW - timedelta(days=7 * week + 1 + (i % 6)) for i in range(n)]
    return out


def test_coverage_start_stops_at_the_sparse_weeks():
    from pipeline.priority import coverage_start

    # Swiggy-like: two full weeks, then a trickle of old reviews
    dates = _weekly([1700, 1400, 8, 7, 11])
    assert coverage_start(dates, NOW) == NOW - timedelta(days=14)
    # steady app: every week counts, so history reaches the oldest week
    steady = _weekly([100, 110, 105, 98, 102, 95])
    assert coverage_start(steady, NOW) == NOW - timedelta(days=42)
    assert coverage_start([], NOW) == NOW


def test_growth_is_none_without_28_days_of_history():
    recent = [NOW - timedelta(days=d) for d in (1, 2, 3, 4)]
    assert growth_14d(recent, NOW, NOW - timedelta(days=14)) is None
    assert growth_14d(recent, NOW, NOW - timedelta(days=28)) == 4
    assert growth_14d(recent, NOW) == 4  # unknown history: unchanged behaviour


def test_priority_ignores_growth_when_it_is_unavailable():
    stats = [
        {"volume": 100, "growth": None, "avg_rating": 1.0, "avg_severity": 3.0},
        {"volume": 50, "growth": None, "avg_rating": 5.0, "avg_severity": 1.0},
    ]
    top, low = priority_scores(stats)
    assert top == pytest.approx(0.40 + 0.20 + 0.15)  # growth term is 0
    assert low == pytest.approx(0.40 * 0.5)
