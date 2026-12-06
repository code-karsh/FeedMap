"""Priority score. The formula is shown on the website, so keep it exactly like this."""

from datetime import datetime, timedelta

W_VOLUME, W_GROWTH, W_RATING, W_SEVERITY = 0.40, 0.25, 0.20, 0.15

MIN_HISTORY_DAYS = 28  # growth compares two 14-day windows, so it needs 28 days of full history
WINDOW_DAYS = 7
SPARSE_SHARE = 0.25  # a week with under 25% of the latest week's reviews is not fully scraped


def coverage_start(dates: list[datetime], now: datetime) -> datetime:
    """Where this app's fully scraped history begins.

    The scraper takes the newest reviews up to a cap per language, so for a busy app it may only
    reach back a week or two. Older reviews that still show up are sparse (they come from a
    smaller language feed). Walk back week by week from `now` until a week has under 25% of the
    latest week's reviews; the history starts where that walk stops.
    """
    latest = sum(now - timedelta(days=WINDOW_DAYS) < d <= now for d in dates)
    if latest == 0:
        return now
    weeks = 1
    while weeks <= (now - min(dates)).days // WINDOW_DAYS + 1:
        lo = now - timedelta(days=WINDOW_DAYS * (weeks + 1))
        hi = now - timedelta(days=WINDOW_DAYS * weeks)
        if sum(lo < d <= hi for d in dates) < SPARSE_SHARE * latest:
            break
        weeks += 1
    return now - timedelta(days=WINDOW_DAYS * weeks)


def growth_14d(
    dates: list[datetime], now: datetime, history_start: datetime | None = None
) -> float | None:
    """(last 14 days - previous 14 days) / max(previous, 1).

    None when the app's fully scraped history (`history_start`) is shorter than 28 days: the
    previous window would be mostly missing data, which makes growth look huge.
    """
    if history_start is not None and (now - history_start).days < MIN_HISTORY_DAYS:
        return None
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
    if any(s["growth"] is None for s in stats):  # no usable history: growth adds nothing
        growth_norm = [0.0] * len(stats)
    else:
        growth_norm = _minmax([s["growth"] for s in stats])
    severity_norm = [(s["avg_severity"] - 1) / 2 for s in stats]
    return [
        W_VOLUME * v + W_GROWTH * g + W_RATING * (5 - s["avg_rating"]) / 4 + W_SEVERITY * sev
        for s, v, g, sev in zip(stats, volume_norm, growth_norm, severity_norm, strict=True)
    ]
