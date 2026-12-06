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
