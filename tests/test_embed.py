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
