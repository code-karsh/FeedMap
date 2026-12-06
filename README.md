# Feedmap

Turns what Indian users write about an app (English, Hinglish, romanized Hindi, Indian
languages) into a ranked roadmap.

## Setup

1. Install [uv](https://docs.astral.sh/uv/), then run `uv sync`.
2. Copy `.env.example` to `.env` and fill it in.
3. Run `supabase/migrations/001_init.sql` once in the Supabase SQL Editor.
4. `uv run python -m pipeline.run_daily`

## Tests

    uv run pytest
    uv run ruff check .
