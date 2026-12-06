"""Small Supabase helpers."""

import json

PAGE = 1000  # Supabase returns at most 1000 rows per request


def fetch_all(make_query) -> list[dict]:
    """Page through a query. `make_query()` must return a fresh, ordered query each call."""
    rows: list[dict] = []
    while True:
        page = make_query().range(len(rows), len(rows) + PAGE - 1).execute().data
        rows += page
        if len(page) < PAGE:
            return rows


def to_vector(values: list[float]) -> str:
    return "[" + ",".join(f"{v:.6f}" for v in values) + "]"


def from_vector(value) -> list[float]:
    return json.loads(value) if isinstance(value, str) else list(value)
