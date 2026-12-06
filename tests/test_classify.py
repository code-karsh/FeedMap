from unittest.mock import patch

from pipeline import classify
from pipeline.classify import Batch, Result

REVIEWS = [
    {"review_id": "a", "text": "The app crashes on payment", "rating": 1},
    {"review_id": "b", "text": "paisa kat gaya refund nahi aaya", "rating": 1},
    {"review_id": "c", "text": "ok", "rating": 3},
]


def res(i, **kw):
    base = dict(
        id=i, language="hinglish", gloss_en="g", type="bug", severity=3, sentiment="negative"
    )
    return Result(**{**base, **kw})


def test_rules_override_and_gloss(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL_FAST", "m")
    out = Batch(
        results=[res("a", language="hinglish", gloss_en="x"), res("b"), res("c", type="other")]
    )
    with patch.object(classify, "generate_json", return_value=out):
        stored = classify.classify_reviews(REVIEWS)
    assert stored["a"]["language"] == "en"  # rule beat the LLM
    assert stored["a"]["gloss_en"] == REVIEWS[0]["text"]  # English text is its own gloss
    assert stored["b"]["language"] == "hinglish" and stored["b"]["gloss_en"] == "g"
    assert stored["b"]["script"] == "latin"


def test_failure_marks_other(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL_FAST", "m")
    with patch.object(classify, "generate_json", return_value=None):
        stored = classify.classify_reviews(REVIEWS)
    assert all(v["type"] == "other" for v in stored.values())


def test_missing_id_marks_other(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL_FAST", "m")
    with patch.object(classify, "generate_json", return_value=Batch(results=[res("a")])):
        stored = classify.classify_reviews(REVIEWS)
    assert stored["a"]["type"] == "bug" and stored["b"]["type"] == "other"


def test_pending_skips_chunk_when_gemini_down():
    from unittest.mock import MagicMock

    from google.genai import errors

    db = MagicMock()
    db.table().select().is_().order().limit().execute().data = REVIEWS
    err = errors.APIError(503, {"error": {"message": "busy"}})
    with patch.object(classify, "classify_reviews", side_effect=err):
        assert classify.classify_pending(db) == 0
    db.table().upsert.assert_not_called()


def test_service_type_is_valid():
    assert res("a", type="service").type == "service"


def test_baseline_payload_has_no_language_hint(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL_FAST", "m")
    with patch.object(classify, "generate_json", return_value=None) as gen:
        classify.classify_reviews(REVIEWS, baseline=True)
    assert "lang_hint" not in gen.call_args.kwargs["prompt"]
