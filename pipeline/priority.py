"""Priority score. The formula is shown on the website, so keep it exactly like this."""

from datetime import datetime, timedelta

W_VOLUME, W_GROWTH, W_RATING, W_SEVERITY = 0.40, 0.25, 0.20, 0.15


def growth_14d(dates: list[datetime], now: datetime) -> float:
    """(last 14 days - previous 14 days) / max(previous, 1)."""
    recent = sum(now - timedelta(days=14) <= d <= now for d in dates)
    prev = sum(now - timedelta(days=28) <= d < now - timedelta(days=14) for d in dates)
    return (recent - prev) / max(prev, 1)


def _minmax(values: list[float]) -> list[float]:
    lo, hi = min(values), max(values)
    return [0.0 if hi == lo else (v - lo) / (hi - lo) for v in values]


def priority_scores(stats: list[dict]) -> list[float]:
    """stats: per theme of ONE app: volume, growth, avg_rating, avg_severity."""
    if not stats:
        return []
    top = max(s["volume"] for s in stats) or 1
    volume_norm = [s["volume"] / top for s in stats]
    growth_norm = _minmax([s["growth"] for s in stats])
    severity_norm = [(s["avg_severity"] - 1) / 2 for s in stats]
    return [
        W_VOLUME * v + W_GROWTH * g + W_RATING * (5 - s["avg_rating"]) / 4 + W_SEVERITY * sev
        for s, v, g, sev in zip(stats, volume_norm, growth_norm, severity_norm, strict=True)
    ]
