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
