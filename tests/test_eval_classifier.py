import pytest
from google.genai import errors

from evals import classifier


def run(monkeypatch, capsys, argv, error):
    monkeypatch.setenv("GEMINI_MODEL_FAST", "m")
    monkeypatch.setattr(classifier, "load_dotenv", lambda: None)
    monkeypatch.setattr(classifier, "get_client", lambda: None)
    monkeypatch.setattr(classifier, "load_gold", lambda n: [])
    monkeypatch.setattr(classifier, "add_ratings", lambda db, rows: None)

    def boom(rows, baseline):
        raise error

    monkeypatch.setattr(classifier, "predict", boom)
    classifier.main(argv)
    return capsys.readouterr().out


def test_quota_error_becomes_warning_with_flag(monkeypatch, capsys):
    err = errors.APIError(429, {"error": {"message": "quota"}})
    out = run(monkeypatch, capsys, ["--skip-on-quota"], err)
    assert out.startswith("::warning")


def test_quota_error_fails_without_flag(monkeypatch, capsys):
    err = errors.APIError(429, {"error": {"message": "quota"}})
    with pytest.raises(errors.APIError):
        run(monkeypatch, capsys, [], err)


def test_other_errors_still_fail_with_flag(monkeypatch, capsys):
    err = errors.APIError(400, {"error": {"message": "bad request"}})
    with pytest.raises(errors.APIError):
        run(monkeypatch, capsys, ["--skip-on-quota"], err)
