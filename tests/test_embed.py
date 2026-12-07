from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from pipeline import embed


def test_embed_texts_normalizes():
    resp = SimpleNamespace(embeddings=[SimpleNamespace(values=[3.0, 4.0])])
    fake = SimpleNamespace(models=SimpleNamespace(embed_content=lambda **kw: resp))
    with patch.object(embed, "_gemini", return_value=fake):
        out = embed.embed_texts(["hi"], model="m")
    assert out == [[pytest.approx(0.6), pytest.approx(0.8)]]


def test_embed_pending_stores_vectors():
    db = MagicMock()
    row = {"review_id": "a", "app_id": 1, "text": "t", "rating": 3,
           "review_date": "2026-01-01", "gloss_en": "g"}
    with (
        patch.object(embed, "fetch_all", return_value=[row]),
        patch.object(embed, "embed_texts", return_value=[[1.0, 0.0]]),
    ):
        assert embed.embed_pending(db) == 1
    saved = db.table().upsert.call_args[0][0][0]
    assert saved["embedding"] == "[1.000000,0.000000]" and "gloss_en" not in saved


def test_embed_pending_stops_on_daily_quota():
    from google.genai import errors

    db = MagicMock()
    row = {"review_id": "a", "app_id": 1, "text": "t", "rating": 3,
           "review_date": "2026-01-01", "gloss_en": "g"}
    err = errors.APIError(
        429, {"error": {"message": "EmbedContentRequestsPerDayPerUserPerProjectPerModel-FreeTier"}}
    )
    with (
        patch.object(embed, "fetch_all", return_value=[row] * 250),
        patch.object(embed, "embed_texts", side_effect=err) as call,
    ):
        assert embed.embed_pending(db) == 0
    assert call.call_count == 1  # stopped at the first chunk, did not try all three
    db.table().upsert.assert_not_called()


def test_embed_pending_does_non_english_first():
    db = MagicMock()

    def row(rid, lang, date):
        return {"review_id": rid, "app_id": 1, "text": "t", "rating": 3,
                "review_date": date, "gloss_en": "g", "language": lang}

    # Newest first, as the query returns them: three English, then older non-English.
    rows = [row("e1", "en", "03"), row("e2", "en", "02"), row("h1", "hinglish", "01"),
            row("d1", "hi_deva", "00")]
    with (
        patch.object(embed, "fetch_all", return_value=rows),
        patch.object(embed, "embed_texts", side_effect=lambda texts: [[1.0, 0.0]] * len(texts)),
    ):
        assert embed.embed_pending(db, limit=2) == 2
    saved = [r["review_id"] for r in db.table().upsert.call_args[0][0]]
    assert saved == ["h1", "d1"]  # non-English first, even though English is newer
