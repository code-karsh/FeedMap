from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from pipeline import tickets


def db_with(status):
    db = MagicMock()
    q = db.table.return_value
    q.select.return_value.eq.return_value.execute.side_effect = [
        SimpleNamespace(data=[{"id": 1, "prd_id": 5, "status": status}]),
        SimpleNamespace(data=[{"markdown": "# md", "theme_id": 9}]),
        SimpleNamespace(data=[{"name": "Theme"}]),
    ]
    return db


@pytest.mark.parametrize("status", ["draft", "filed"])
def test_refuses_unless_approved(status):
    post = MagicMock()
    with pytest.raises(tickets.NotApproved):
        tickets.file_ticket(db_with(status), 1, post=post)
    post.assert_not_called()


def test_files_approved(monkeypatch):
    monkeypatch.setenv("GITHUB_TICKETS_REPO", "o/r")
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    db = db_with("approved")
    post = MagicMock()
    post.return_value.json.return_value = {"html_url": "https://github.com/o/r/issues/1"}
    assert tickets.file_ticket(db, 1, post=post) == "https://github.com/o/r/issues/1"
    assert post.call_args.args[0] == "https://api.github.com/repos/o/r/issues"
    assert post.call_args.kwargs["json"] == {"title": "Theme", "body": "# md"}
    db.table().update.assert_called_with({"status": "filed", "github_issue_url":
                                          "https://github.com/o/r/issues/1"})


def test_draft_is_idempotent():
    db = MagicMock()
    db.table().select().eq().execute.return_value = SimpleNamespace(data=[{"id": 1}])
    tickets.draft_ticket(db, 5)
    db.table().insert.assert_not_called()
