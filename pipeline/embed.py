"""Embed review glosses with Gemini (768 dimensions)."""

import math
import os

from google.genai import errors, types

from pipeline.db import fetch_all, to_vector
from pipeline.llm import _call_with_retry, _gemini

DIMS = 768
BATCH = 100


def embed_texts(texts: list[str], model: str | None = None) -> list[list[float]]:
    model = model or os.environ["GEMINI_EMBED_MODEL"]
    resp = _call_with_retry(
        lambda: _gemini().models.embed_content(
            model=model,
            contents=texts,
            config=types.EmbedContentConfig(output_dimensionality=DIMS, task_type="CLUSTERING"),
        )
    )
    return [_normalize(e.values) for e in resp.embeddings]


def _normalize(v: list[float]) -> list[float]:
    # Truncated embeddings are not unit length; normalize so cosine distance behaves.
    norm = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / norm for x in v]


def embed_pending(db, limit: int = 20000) -> int:
    rows = fetch_all(
        lambda: db.table("reviews")
        .select("review_id,app_id,text,rating,review_date,gloss_en")
        .is_("embedding", "null")
        .not_.is_("gloss_en", "null")
        .order("review_id")
    )[:limit]
    done = 0
    for i in range(0, len(rows), BATCH):
        chunk = rows[i : i + BATCH]
        try:
            vectors = embed_texts([r["gloss_en"] for r in chunk])
        except errors.APIError as e:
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
