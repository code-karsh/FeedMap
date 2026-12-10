from unittest.mock import patch

from pipeline import graph
from pipeline.prd import SECTIONS, Claim, PRDDraft
from pipeline.verify import Verdict

THEME = {"name": "T", "volume": 3}
REVIEWS = [{"review_id": "r1", "text": "t", "rating": 1}, {"review_id": "r2", "text": "u",
                                                           "rating": 2}]


def draft(texts):
    base = {s: [] for s in SECTIONS}
    base["problem"] = [Claim(text=t, review_ids=["r1"]) for t in texts]
    return PRDDraft(**base)


def verdicts(*flags):
    return [Verdict(index=i, supported=f, reason="why") for i, f in enumerate(flags)]


def run(writes, verifies):
    with (
        patch.object(graph, "write_prd", side_effect=writes) as w,
        patch.object(graph, "verify_claims", side_effect=verifies) as v,
    ):
        return graph.run_theme(THEME, REVIEWS), w, v


def test_all_supported_no_rewrite():
    res, w, v = run([draft(["a", "b"])], [verdicts(True, True)])
    assert w.call_count == 1 and v.call_count == 1
    assert [c.text for c in res["sections"]["problem"]] == ["a", "b"]
    assert res["draft_supported"] == 2 and res["draft_total"] == 2


def test_rewrite_fixes_claim():
    res, w, v = run(
        [draft(["a", "bad"]), draft(["a", "fixed"])],
        [verdicts(True, False), verdicts(True, True)],
    )
    assert w.call_args_list[1].kwargs["rejected"][0]["claim"] == "bad"
    assert [c.text for c in res["sections"]["problem"]] == ["a", "fixed"]
    assert res["draft_supported"] == 1 and res["rewrite_supported"] == 2


def test_still_unsupported_after_rewrite_is_dropped_and_no_second_rewrite():
    res, w, v = run(
        [draft(["a", "bad"]), draft(["a", "still bad"])],
        [verdicts(True, False), verdicts(True, False)],
    )
    assert w.call_count == 2 and v.call_count == 2
    assert [c.text for c in res["sections"]["problem"]] == ["a"]


def test_invented_review_id_never_reaches_verifier():
    bad = PRDDraft(**{**{s: [] for s in SECTIONS},
                      "problem": [Claim(text="x", review_ids=["nope"])]})
    res, w, v = run([bad], [])
    assert res["failed"] and v.call_count == 0


def test_writer_failure_and_all_dropped_fail_cleanly():
    res, *_ = run([None], [])
    assert res["failed"]
    res, *_ = run([draft(["a"]), draft(["b"])], [verdicts(False), verdicts(False)])
    assert res["failed"]


def test_rewrite_failure_keeps_supported_only():
    res, w, v = run([draft(["a", "bad"]), None], [verdicts(True, False)])
    assert v.call_count == 1
    assert [c.text for c in res["sections"]["problem"]] == ["a"]


def cite(*ids):
    base = {s: [] for s in SECTIONS}
    base["problem"] = [Claim(text=f"c{n}", review_ids=[i]) for n, i in enumerate(ids)]
    return PRDDraft(**base)


def test_prd_resting_on_too_few_reviews_fails():
    reviews = [{"review_id": f"r{i}", "text": "t", "rating": 1} for i in range(8)]
    for ids, thin in [(["r1"] * 6, True), (["r0", "r1", "r2", "r3", "r4"], False)]:
        with (
            patch.object(graph, "write_prd", return_value=cite(*ids)),
            patch.object(graph, "verify_claims", return_value=verdicts(*[True] * len(ids))),
        ):
            res = graph.run_theme(THEME, reviews)
        assert res["thin_evidence"] is thin and res["failed"] is thin
