"""Gemini calls: JSON output validated by Pydantic, backoff on 429/503, Langfuse tracing."""

import json
import os
import random
import time
from contextlib import nullcontext

from google import genai
from google.genai import errors, types
from pydantic import BaseModel, ValidationError

RETRY_CODES = {429, 500, 503}  # rate limit and transient server errors
MAX_RETRIES = 8

_client: genai.Client | None = None


def _gemini() -> genai.Client:
    global _client
    if _client is None:
        _client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    return _client


def _trace(name: str, model: str, prompt: str):
    """Langfuse generation span, or a no-op when Langfuse keys are missing."""
    if not os.environ.get("LANGFUSE_PUBLIC_KEY"):
        return nullcontext()
    from langfuse import get_client

    return get_client().start_as_current_observation(
        name=name, as_type="generation", model=model, input=prompt
    )


def is_daily_quota(e: errors.APIError) -> bool:
    """A per-day free-tier limit: waiting a few minutes will not help."""
    return e.code == 429 and "PerDay" in str(e)


def _call_with_retry(fn, sleep=time.sleep):
    """Run a Gemini call, backing off on rate limits and transient server errors."""
    for attempt in range(MAX_RETRIES + 1):
        try:
            return fn()
        except errors.APIError as e:
            if e.code not in RETRY_CODES or is_daily_quota(e) or attempt == MAX_RETRIES:
                raise
            sleep(min(2**attempt * 2, 120) + random.random())


def _call_with_backoff(model: str, system: str, prompt: str, sleep=time.sleep):
    return _call_with_retry(
        lambda: _gemini().models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system,
                response_mime_type="application/json",
                temperature=0,
            ),
        ),
        sleep,
    )


def generate_json[T: BaseModel](
    schema: type[T], *, name: str, model: str, system: str, prompt: str, sleep=time.sleep
) -> T | None:
    """Return a validated `schema`, retrying once on invalid JSON. None if it still fails."""
    for _ in range(2):
        with _trace(name, model, prompt) as span:
            resp = _call_with_backoff(model, system, prompt, sleep)
            text = resp.text or ""
            usage = getattr(resp, "usage_metadata", None)
            if span is not None and hasattr(span, "update"):
                span.update(
                    output=text,
                    usage_details={
                        "input": getattr(usage, "prompt_token_count", 0) or 0,
                        "output": getattr(usage, "candidates_token_count", 0) or 0,
                    },
                )
        try:
            return schema.model_validate(json.loads(text))
        except (json.JSONDecodeError, ValidationError):
            continue
    return None
