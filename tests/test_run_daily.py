from unittest.mock import MagicMock, patch

from pipeline import prds, run_daily


def test_prd_cap_stops_after_limit(capsys):
    db = MagicMock()
    db.table().select().execute().data = [{"id": 1, "name": "A"}]
    themes = [{"id": i, "name": f"t{i}"} for i in range(3)]
    result = {"failed": False}
    with (
        patch.object(prds, "top_themes", return_value=themes),
        patch.object(prds, "has_prd", return_value=False),
        patch.object(prds, "sample_reviews", return_value=[{"review_id": "r"}]),
        patch.object(prds, "run_theme", return_value=result),
        patch.object(prds, "save_prd", return_value=1),
        patch.object(prds, "log_faithfulness"),
        patch.object(prds, "draft_ticket"),
    ):
        assert prds.build_prds(db, limit=2) == 2
    assert "cap of 2" in capsys.readouterr().out


def test_backlog_report_lists_leftovers(capsys):
    db = MagicMock()
    with (
        patch.object(run_daily, "count", side_effect=[5, 7, 1]),
        patch.object(run_daily, "count_pending_prds", return_value=3),
        patch.object(run_daily, "stop_reason", return_value="daily quota used up"),
    ):
        run_daily.log_backlog(db)
    out = capsys.readouterr().out
    assert "daily quota used up" in out
    assert "5 unclassified reviews" in out and "7 reviews without an embedding" in out
    assert "1 unnamed themes" in out and "3 top themes without a PRD" in out
