from pipeline.themes import naming_model


def test_naming_model_defaults_to_smart(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL_FAST", "fast-x")
    monkeypatch.setenv("GEMINI_MODEL_SMART", "smart-x")
    monkeypatch.delenv("THEME_NAME_MODEL", raising=False)
    assert naming_model() == "smart-x"


def test_naming_model_fast_flag(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL_FAST", "fast-x")
    monkeypatch.setenv("GEMINI_MODEL_SMART", "smart-x")
    monkeypatch.setenv("THEME_NAME_MODEL", "fast")
    assert naming_model() == "fast-x"
