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


def test_reclassify_updates_only_changed_types(monkeypatch, tmp_path):
    from unittest.mock import MagicMock

    from pipeline import reclassify


    for name, f in (("BACKUP", "backup.json"), ("PROGRESS", "progress.txt")):
        path = tmp_path / f
        monkeypatch.setattr(reclassify, name, path)
    db = MagicMock()
    rows = [
        {"review_id": "a", "text": "t", "rating": 1, "type": "bug"},
        {"review_id": "b", "text": "t", "rating": 1, "type": "ux"},
        {"review_id": "c", "text": "t", "rating": 1, "type": "pricing"},
    ]
    new = {"a": {"type": "service"}, "b": {"type": "ux"}, "c": {"type": "other"}}
    with (
        patch.object(reclassify, "fetch_all", return_value=rows),
        patch.object(reclassify, "classify_reviews", return_value=new),
    ):
        changes = reclassify.reclassify(db)
    assert dict(changes) == {"bug -> service": 1}  # c's `other` is treated as a failed call
    db.table().update.assert_called_once_with({"type": "service"})


def test_reclassify_resumes_after_saved_position(monkeypatch, tmp_path):
    from unittest.mock import MagicMock

    from pipeline import reclassify

    monkeypatch.setattr(reclassify, "BACKUP", tmp_path / "backup.json")
    monkeypatch.setattr(reclassify, "PROGRESS", tmp_path / "progress.txt")
    reclassify.PROGRESS.write_text("b")
    rows = [{"review_id": i, "text": "t", "rating": 1, "type": "bug"} for i in "abc"]
    seen = []

    def fake(chunk):
        seen.extend(r["review_id"] for r in chunk)
        return {r["review_id"]: {"type": "bug"} for r in chunk}

    with (
        patch.object(reclassify, "fetch_all", return_value=rows),
        patch.object(reclassify, "classify_reviews", side_effect=fake),
    ):
        reclassify.reclassify(MagicMock())
    assert seen == ["c"] and reclassify.PROGRESS.read_text() == "c"


def test_pending_stops_at_daily_quota():
    from unittest.mock import MagicMock

    from google.genai import errors

    db = MagicMock()
    many = [{"review_id": str(i), "text": "t", "rating": 1} for i in range(70)]  # 3 batches
    db.table().select().is_().order().limit().execute().data = many
    err = errors.APIError(429, {"error": {"message": "RequestsPerDay"}})
    with patch.object(classify, "classify_reviews", side_effect=err) as cr:
        assert classify.classify_pending(db) == 0
    assert cr.call_count == 1  # did not try the other two batches
