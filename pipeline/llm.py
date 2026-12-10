"""Gemini calls: JSON output validated by Pydantic, backoff on 429/503, Langfuse tracing."""

import json
import os
import random
import time
from collections import Counter
from contextlib import nullcontext

from google import genai
from google.genai import errors, types
from pydantic import BaseModel, ValidationError

RETRY_CODES = {429, 500, 503}  # rate limit and transient server errors
MAX_RETRIES = 5  # backoff 2 + 4 + 8 + 16 + 32 seconds: about a minute per call at worst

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


class GeminiStopped(errors.APIError):
    """Raised instead of calling Gemini once a daily quota or the run's time budget is spent."""

    def __init__(self, reason: str):
        super().__init__(429, {"error": {"message": f"Gemini stopped for this run: {reason}"}})


# Set once per run. After a daily quota 429 (or when the time budget is gone) every later
# Gemini call fails at once, so the run finishes instead of backing off on calls that cannot work.
_stop_reason: str | None = None
_deadline: float | None = None

# Real requests sent to Gemini this run, per step (a retry after a 429 counts again, because
# Google counts it against the daily quota). `calls_failed` is the share that got an error.
calls: Counter = Counter()
calls_failed: Counter = Counter()


def start_run(budget_seconds: float | None = None) -> None:
    """Reset the stop flag and start the run's time budget (None means no limit)."""
    global _stop_reason, _deadline
    calls.clear()
    calls_failed.clear()
    _stop_reason = None
    _deadline = time.monotonic() + budget_seconds if budget_seconds is not None else None


def stop_reason() -> str | None:
    return _stop_reason


def call_summary() -> str:
    """e.g. 'classify 34 (2 failed), embed 9'. Compare with the 500-a-day free-tier limit."""
    if not calls:
        return "none"
    parts = [
        f"{step} {n}" + (f" ({calls_failed[step]} failed)" if calls_failed[step] else "")
        for step, n in sorted(calls.items())
    ]
    return ", ".join(parts) + f" = {sum(calls.values())} requests"


def is_daily_quota(e: errors.APIError) -> bool:
    """A per-day free-tier limit (or a stop for this run): waiting a few minutes will not help."""
    return isinstance(e, GeminiStopped) or (e.code == 429 and "PerDay" in str(e))


def _check_not_stopped() -> None:
    global _stop_reason
    if _stop_reason is None and _deadline is not None and time.monotonic() >= _deadline:
        _stop_reason = "run time budget used up"
    if _stop_reason:
        raise GeminiStopped(_stop_reason)


def _call_with_retry(fn, sleep=time.sleep, step: str = "other"):
    """Run a Gemini call, backing off on rate limits and transient server errors."""
    global _stop_reason
    for attempt in range(MAX_RETRIES + 1):
        _check_not_stopped()
        calls[step] += 1
        try:
            return fn()
        except errors.APIError as e:
            calls_failed[step] += 1
            if is_daily_quota(e):
                _stop_reason = "daily quota used up"
                raise
            if e.code not in RETRY_CODES or attempt == MAX_RETRIES:
                raise
            sleep(min(2**attempt * 2, 120) + random.random())


def _call_with_backoff(
    model: str, system: str, prompt: str, sleep=time.sleep, step: str = "other", schema=None
):
    return _call_with_retry(
        lambda: _gemini().models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system,
                response_mime_type="application/json",
                response_schema=schema,  # Gemini structured output: the reply must fit the schema
                temperature=0,
            ),
        ),
        sleep,
        step,
    )


# The last raw output that failed validation, per call name, so a caller can show why it failed.
last_invalid: dict[str, str] = {}


def generate_json[T: BaseModel](
    schema: type[T], *, name: str, model: str, system: str, prompt: str, sleep=time.sleep
) -> T | None:
    """Return a validated `schema`, retrying once on invalid JSON. None if it still fails."""
    for _ in range(2):
        with _trace(name, model, prompt) as span:
            resp = _call_with_backoff(model, system, prompt, sleep, name, schema)
            text = resp.text or ""
            usage = getattr(resp, "usage_metadata", None)
            if span is not None and hasattr(span, "update"):
                span.update(
                    output=text,
                    usage_details={
                        "input": getattr(usage, "prompt_token_count", 0) or 0,
                        # Thinking tokens are billed as output, so count them too.
                        "output": (getattr(usage, "candidates_token_count", 0) or 0)
                        + (getattr(usage, "thoughts_token_count", 0) or 0),
                    },
                )
        try:
            return schema.model_validate(json.loads(text))
        except (json.JSONDecodeError, ValidationError):
            last_invalid[name] = text
            continue
    return None
