from unittest.mock import patch

from pipeline import prd, verify
from pipeline.prd import Claim, PRDDraft

REVIEWS = {"r1": {"text": "app crashes", "gloss_en": "app crashes"}, "r2": {"text": "x"}}


def draft(**over):
    base = {s: [Claim(text=f"{s} claim", review_ids=["r1"])] for s in prd.SECTIONS}
    return PRDDraft(**{**base, **over})


def test_clean_citations_drops_invented_ids():
    d = draft(
        evidence=[
            Claim(text="mixed", review_ids=["r1", "fake"]),
            Claim(text="all fake", review_ids=["fake"]),
        ]
    )
    cleaned = prd.clean_citations(d, {"r1", "r2"})
    assert [c.review_ids for c in cleaned.evidence] == [["r1"]]
    assert len(cleaned.problem) == 1


def test_claim_requires_a_citation():
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        Claim(text="no cite", review_ids=[])


def test_markdown_has_citations_and_scale():
    md = prd.render_markdown(
        {"name": "Crash on pay", "description": "d", "volume": 12, "avg_rating": 1.5,
         "growth_14d": 0.25},
        {"problem": [Claim(text="Pay crashes.", review_ids=["abcdef123456"])]},
    )
    assert "## Problem" in md and "[abcdef12]" in md and "12 reviews" in md and "+25%" in md


def test_verifier_missing_verdict_is_unsupported():
    claims = [Claim(text="a", review_ids=["r1"]), Claim(text="b", review_ids=["r2"])]
    out = verify.Verdicts(verdicts=[verify.Verdict(index=0, supported=True)])
    with patch.object(verify, "generate_json", return_value=out):
        res = verify.verify_claims(claims, REVIEWS, model="m")
    assert [v.supported for v in res] == [True, False]


def test_verifier_failure_rejects_everything():
    claims = [Claim(text="a", review_ids=["r1"])]
    with patch.object(verify, "generate_json", return_value=None):
        assert verify.verify_claims(claims, REVIEWS, model="m")[0].supported is False
