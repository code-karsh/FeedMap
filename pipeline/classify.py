"""Language layer + classifier. One batched Gemini call per ~30 reviews."""

import json
import os
from typing import Literal

from google.genai import errors
from pydantic import BaseModel, Field

from pipeline.language import detect_script, tag_language
from pipeline.llm import generate_json, is_daily_quota, stop_reason

BATCH_SIZE = 30
# Bump this when the label set or its definitions change. Reviews stored with an older
# `label_version` (or none) are picked up by pipeline.reclassify. 2 = added `service`.
LABEL_VERSION = 2

Language = Literal["en", "hi_deva", "hi_latn", "hinglish", "other_indic", "other"]
ReviewType = Literal["bug", "feature_request", "ux", "pricing", "service", "praise", "other"]
Sentiment = Literal["positive", "neutral", "negative"]

# Definitions shared by the production prompt and the eval baseline, so the two differ only in
# language handling (hint, gloss, language-aware instructions), not in what the labels mean.
TYPE_DEFINITIONS = """bug (the app itself is broken or failing), feature_request, ux (hard to \
use, confusing, slow UI), pricing (fees, charges, offers), service (the real-world operation \
failed: late or missing orders, delivery partner behaviour, refunds, support not responding, \
food quality), praise (only positive), other"""
SEVERITY_DEFINITIONS = """1 minor annoyance, 2 hurts usage, 3 blocks use or loses money. \
Praise is 1."""

SYSTEM = f"""You analyse Google Play reviews of Indian apps. Reviews may be English, Hindi in \
Devanagari, romanized Hindi, Hinglish (Hindi and English mixed), or other Indian languages. \
Understand the meaning in the original language. Do not judge by English words alone.

For each review return:
- id: the same id you were given
- language: one of en, hi_deva, hi_latn (romanized Hindi, almost no English), hinglish (Hindi \
and English mixed), other_indic, other. If lang_hint is not null, copy it.
- gloss_en: a faithful English translation (keep app names). Copy the text if already English.
- type: {TYPE_DEFINITIONS}.
- severity: {SEVERITY_DEFINITIONS}
- sentiment: positive, neutral or negative.

Return JSON: {{"results": [{{"id": ..., "language": ..., "gloss_en": ..., "type": ..., \
"severity": ..., "sentiment": ...}}]}}. One result per review, same order."""

# English-first prompt, used only as the eval baseline: no language handling at all. It has the
# same type and severity definitions as SYSTEM.
BASELINE_SYSTEM = f"""You classify app reviews written in English. For each review return:
- id: the same id you were given
- type: {TYPE_DEFINITIONS}.
- severity: {SEVERITY_DEFINITIONS}
- sentiment: positive, neutral or negative.

Return JSON: {{"results": [{{"id": ..., "type": ..., "severity": ..., "sentiment": ...}}]}}. \
One result per review."""


class Result(BaseModel):
    id: str
    language: Language = "other"
    gloss_en: str = ""
    type: ReviewType
    severity: int = Field(ge=1, le=3)
    sentiment: Sentiment


class Batch(BaseModel):
    results: list[Result]


class BaselineResult(BaseModel):
    id: str
    type: ReviewType
    severity: int = Field(ge=1, le=3)
    sentiment: Sentiment


class BaselineBatch(BaseModel):
    results: list[BaselineResult]


def _fallback(text: str, hint: str | None) -> dict:
    """Used when Gemini fails twice: mark the review `other`."""
    return {
        "language": hint or "other",
        "script": detect_script(text),
        "gloss_en": text if hint == "en" else None,
        "type": "other",
        "severity": 1,
        "sentiment": "neutral",
        "label_version": None,  # not really classified: stays eligible for reclassifying
    }


def classify_reviews(reviews: list[dict], baseline: bool = False, model: str | None = None) -> dict:
    """reviews: dicts with review_id, text, rating. Returns {review_id: columns to store}."""
    model = model or os.environ["GEMINI_MODEL_FAST"]
    hints = {r["review_id"]: tag_language(r["text"]) for r in reviews}
    payload = [
        {"id": r["review_id"], "text": r["text"], "rating": r["rating"],
         "lang_hint": hints[r["review_id"]]}
        for r in reviews
    ]
    if baseline:
        for item in payload:
            del item["lang_hint"]  # the baseline gets no language layer at all
        out = generate_json(
            BaselineBatch, name="classify-baseline", model=model, system=BASELINE_SYSTEM,
            prompt=json.dumps(payload, ensure_ascii=False),
        )
    else:
        out = generate_json(
            Batch, name="classify", model=model, system=SYSTEM,
            prompt=json.dumps(payload, ensure_ascii=False),
        )
    by_id = {x.id: x for x in out.results} if out else {}

    stored = {}
    for r in reviews:
        rid, text = r["review_id"], r["text"]
        res = by_id.get(rid)
        hint = hints[rid]
        if res is None:
            stored[rid] = _fallback(text, hint)
            continue
        language = hint or getattr(res, "language", "other")
        gloss = text if language == "en" else (getattr(res, "gloss_en", "") or None)
        stored[rid] = {
            "language": language,
            "script": detect_script(text),
            "gloss_en": gloss,
            "type": res.type,
            "severity": res.severity,
            "sentiment": res.sentiment,
            "label_version": LABEL_VERSION,
        }
    return stored


def classify_pending(db, limit: int = 1000) -> int:
    """Classify reviews with no type yet. Never changes `text`."""
    rows = (
        db.table("reviews")
        .select("review_id,app_id,text,rating,review_date")
        .is_("type", "null")
        .order("review_date", desc=True)
        .limit(limit)
        .execute()
        .data
    )
    done = 0
    for i in range(0, len(rows), BATCH_SIZE):
        chunk = rows[i : i + BATCH_SIZE]
        try:
            results = classify_reviews(chunk)
        except errors.APIError as e:
            # Leave these untyped so the next run retries them.
            if is_daily_quota(e):
                print(f"Classification stopped ({stop_reason()}); the rest waits for the next run.")
                break
            print(f"Skipping {len(chunk)} reviews: Gemini error {e.code}")
            continue
        db.table("reviews").upsert(
            [{**r, **results[r["review_id"]]} for r in chunk], on_conflict="review_id"
        ).execute()
        done += len(chunk)
    return done
