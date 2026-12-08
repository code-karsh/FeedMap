"""Embed review glosses with Gemini (768 dimensions)."""

import math
import os

from google.genai import errors, types

from pipeline.db import fetch_all, to_vector
from pipeline.llm import _call_with_retry, _gemini, is_daily_quota, stop_reason

DIMS = 768
BATCH = 100
# Free tier: 1,000 embed requests per day and every text counts as one. Stay under it.
DAILY_CAP = 900


def embed_texts(texts: list[str], model: str | None = None) -> list[list[float]]:
    model = model or os.environ["GEMINI_EMBED_MODEL"]
    resp = _call_with_retry(
        lambda: _gemini().models.embed_content(
            model=model,
            contents=texts,
            config=types.EmbedContentConfig(output_dimensionality=DIMS, task_type="CLUSTERING"),
        ),
        step="embed",
    )
    return [_normalize(e.values) for e in resp.embeddings]


def _normalize(v: list[float]) -> list[float]:
    # Truncated embeddings are not unit length; normalize so cosine distance behaves.
    norm = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / norm for x in v]


def embed_pending(db, limit: int = DAILY_CAP) -> int:
    """Embed non-praise reviews, non-English first and newest first within each group.

    Praise is never clustered, so it is skipped. Non-English reviews go first because they are
    the minority and would otherwise wait behind thousands of English ones, leaving themes (and
    PRD evidence) English-only.
    """
    rows = fetch_all(
        lambda: db.table("reviews")
        .select("review_id,app_id,text,rating,review_date,gloss_en,language")
        .is_("embedding", "null")
        .not_.is_("gloss_en", "null")
        .neq("type", "praise")
        .order("review_date", desc=True)
    )
    rows.sort(key=lambda r: r.get("language") == "en")  # stable: False (non-English) first
    rows = rows[:limit]
    done = 0
    for i in range(0, len(rows), BATCH):
        chunk = rows[i : i + BATCH]
        try:
            vectors = embed_texts([r["gloss_en"] for r in chunk])
        except errors.APIError as e:
            if is_daily_quota(e):
                print(f"Embedding stopped ({stop_reason()}); the rest waits for the next run.")
                break
            print(f"Skipping {len(chunk)} embeddings: Gemini error {e.code}")
            continue
        db.table("reviews").upsert(
            [
                {k: r[k] for k in ("review_id", "app_id", "text", "rating", "review_date")}
                | {"embedding": to_vector(v)}
                for r, v in zip(chunk, vectors, strict=True)
            ],
            on_conflict="review_id",
        ).execute()
        done += len(chunk)
    return done
