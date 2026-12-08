from types import SimpleNamespace
from unittest.mock import patch

from google.genai import errors
from pydantic import BaseModel

from pipeline import llm


class Out(BaseModel):
    x: int


def resp(text):
    return SimpleNamespace(text=text, usage_metadata=None)


def test_retries_once_on_bad_json(monkeypatch):
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
    with patch.object(llm, "_call_with_backoff", side_effect=[resp("nope"), resp('{"x": 2}')]):
        assert llm.generate_json(Out, name="t", model="m", system="s", prompt="p").x == 2


def test_gives_up_after_second_bad_json(monkeypatch):
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
    with patch.object(llm, "_call_with_backoff", side_effect=[resp("nope"), resp("{}")]):
        assert llm.generate_json(Out, name="t", model="m", system="s", prompt="p") is None


def test_backoff_on_429():
    err = errors.APIError(429, {"error": {"message": "quota"}})
    calls = []

    class Models:
        def generate_content(self, **kw):
            calls.append(1)
            if len(calls) < 3:
                raise err
            return resp("{}")

    with patch.object(llm, "_gemini", return_value=SimpleNamespace(models=Models())):
        llm._call_with_backoff("m", "s", "p", sleep=lambda s: None)
    assert len(calls) == 3


def test_daily_quota_is_not_retried():
    err = errors.APIError(
        429, {"error": {"message": "EmbedContentRequestsPerDayPerUserPerProjectPerModel"}}
    )
    calls = []

    def boom():
        calls.append(1)
        raise err

    try:
        llm._call_with_retry(boom, sleep=lambda s: None)
    except errors.APIError:
        pass
    assert len(calls) == 1 and llm.is_daily_quota(err)


def daily_quota_error():
    msg = "GenerateRequestsPerDayPerProjectPerModel-FreeTier"
    return errors.APIError(429, {"error": {"message": msg}})


def test_no_gemini_calls_after_daily_quota():
    llm.start_run()
    calls = []

    def boom():
        calls.append(1)
        raise daily_quota_error()

    for _ in range(3):
        try:
            llm._call_with_retry(boom, sleep=lambda s: None)
        except errors.APIError as e:
            assert llm.is_daily_quota(e)
    assert len(calls) == 1  # the 2nd and 3rd calls never reached Gemini
    assert llm.stop_reason() == "daily quota used up"
    llm.start_run()


def test_time_budget_stops_gemini_calls():
    llm.start_run(0)
    calls = []
    try:
        llm._call_with_retry(lambda: calls.append(1), sleep=lambda s: None)
    except llm.GeminiStopped:
        pass
    assert calls == [] and llm.stop_reason() == "run time budget used up"
    llm.start_run()


def test_per_minute_429_still_backs_off_then_gives_up():
    llm.start_run()
    err = errors.APIError(429, {"error": {"message": "RequestsPerMinute"}})
    calls, sleeps = [], []

    def boom():
        calls.append(1)
        raise err

    try:
        llm._call_with_retry(boom, sleep=sleeps.append)
    except errors.APIError:
        pass
    assert len(calls) == llm.MAX_RETRIES + 1 and len(sleeps) == llm.MAX_RETRIES
    assert llm.stop_reason() is None  # a per-minute limit does not stop the run


def test_call_counter_counts_every_request_including_retries():
    llm.start_run()
    err = errors.APIError(429, {"error": {"message": "RequestsPerMinute"}})
    attempts = []

    def flaky():
        attempts.append(1)
        if len(attempts) < 3:
            raise err
        return "ok"

    assert llm._call_with_retry(flaky, sleep=lambda s: None, step="classify") == "ok"
    llm._call_with_retry(lambda: "ok", step="embed")
    assert llm.calls == {"classify": 3, "embed": 1}
    assert llm.calls_failed == {"classify": 2}
    assert llm.call_summary() == "classify 3 (2 failed), embed 1 = 4 requests"
    llm.start_run()
    assert llm.call_summary() == "none"


def test_schema_is_sent_as_gemini_response_schema():
    from unittest.mock import MagicMock

    client = MagicMock()
    with patch.object(llm, "_gemini", return_value=client):
        llm._call_with_backoff("m", "s", "p", sleep=lambda s: None, schema=Out)
    config = client.models.generate_content.call_args.kwargs["config"]
    assert config.response_schema is Out
