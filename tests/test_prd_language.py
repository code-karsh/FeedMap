"""PRD language coverage: sampling, writer payload, rewrite trigger, gap recording."""

import json
from unittest.mock import MagicMock, patch

from pipeline import graph, prd, prds
from pipeline.db import to_vector
from pipeline.prd import SECTIONS, Claim, PRDDraft, language_coverage
from pipeline.verify import Verdict

THEME = {"name": "T", "volume": 4}


def rev(rid, lang, close=True):
    return {"review_id": rid, "text": rid, "rating": 1, "language": lang, "close": close}


def draft(*claims):
    base = {s: [] for s in SECTIONS}
    base["problem"] = [Claim(text=t, review_ids=ids) for t, ids in claims]
    return PRDDraft(**base)


# --- coverage --------------------------------------------------------------------------


def test_coverage_requires_only_close_reviews_and_records_gaps():
    reviews = [
        rev("e1", "en"),
        rev("h1", "hinglish"),
        rev("d1", "hi_deva", close=False),  # far from the theme: never required
        rev("o1", "other"),  # "other" is not a language group
    ]
    cov = language_coverage([Claim(text="x", review_ids=["e1"])], reviews)
    assert cov["required"] == ["en", "hinglish"]
    assert cov["cited"] == {"en": 1}
    assert cov["gaps"] == ["hinglish"]


def test_coverage_counts_distinct_cited_reviews_per_group():
    reviews = [rev("h1", "hinglish"), rev("h2", "hinglish"), rev("e1", "en")]
    claims = [Claim(text="a", review_ids=["h1", "h2"]), Claim(text="b", review_ids=["h1", "e1"])]
    cov = language_coverage(claims, reviews)
    assert cov["cited"] == {"en": 1, "hinglish": 2} and cov["gaps"] == []


def test_coverage_with_no_language_info_has_no_gaps():
    cov = language_coverage([Claim(text="a", review_ids=["r"])], [{"review_id": "r"}])
    assert cov == {"required": [], "cited": {}, "gaps": []}


# --- writer payload --------------------------------------------------------------------


def test_writer_sees_language_and_never_told_to_force_citations():
    with patch.object(prd, "generate_json", return_value=None) as gen:
        prd.write_prd(
            THEME, [rev("h1", "hinglish")], rejected=[], uncovered=["hinglish"], model="m"
        )
    payload = json.loads(gen.call_args.kwargs["prompt"])
    assert payload["reviews"][0]["language"] == "hinglish"
    assert payload["uncovered_language_tags"] == ["hinglish"]
    assert "never force" in payload["instruction"] and "ONLY if" in payload["instruction"]
    assert gen.call_args.kwargs["name"] == "prd-rewrite"
    assert "never cite a review just to cover" in prd.WRITER_SYSTEM.lower()


def test_first_draft_has_no_rewrite_instruction():
    with patch.object(prd, "generate_json", return_value=None) as gen:
        prd.write_prd(THEME, [rev("h1", "hinglish")], model="m")
    assert "instruction" not in json.loads(gen.call_args.kwargs["prompt"])
    assert gen.call_args.kwargs["name"] == "prd-write"


def test_markdown_shows_languages_cited_and_gaps():
    sections = {"problem": [Claim(text="x", review_ids=["abcdefghij"])]}
    cov = {"required": ["en", "hinglish"], "cited": {"en": 2}, "gaps": ["hinglish"]}
    md = prd.render_markdown({"name": "T", "volume": 4}, sections, cov)
    assert "English 2" in md and "No supported citation from: Hinglish" in md
    plain = prd.render_markdown({"name": "T", "volume": 4}, sections)
    assert "Reviews cited by language" not in plain


# --- graph -----------------------------------------------------------------------------

REVIEWS = [rev("e1", "en"), rev("h1", "hinglish"), rev("d1", "hi_deva", close=False)]


def run(writes, verifies, reviews=REVIEWS):
    with (
        patch.object(graph, "write_prd", side_effect=writes) as w,
        patch.object(graph, "verify_claims", side_effect=verifies) as v,
    ):
        return graph.run_theme(THEME, reviews), w, v


def ok(n):
    return [Verdict(index=i, supported=True) for i in range(n)]


def test_missing_language_triggers_one_rewrite_that_adds_the_citation():
    res, w, v = run(
        [draft(("a", ["e1"])), draft(("a", ["e1"]), ("b", ["h1"]))],
        [ok(1), ok(2)],
    )
    assert w.call_count == 2 and v.call_count == 2
    assert w.call_args_list[1].kwargs["uncovered"] == ["hinglish"]
    assert res["coverage"]["gaps"] == [] and res["coverage"]["cited"] == {"en": 1, "hinglish": 1}


def test_gap_is_recorded_not_forced_when_rewrite_cannot_cover():
    res, w, v = run([draft(("a", ["e1"])), draft(("a", ["e1"]))], [ok(1), ok(1)])
    assert w.call_count == 2  # one rewrite only
    assert res["coverage"]["gaps"] == ["hinglish"]
    assert [c.text for c in res["sections"]["problem"]] == ["a"]


def test_far_away_language_alone_never_triggers_a_rewrite():
    reviews = [rev("e1", "en"), rev("d1", "hi_deva", close=False)]
    res, w, v = run([draft(("a", ["e1"]))], [ok(1)], reviews)
    assert w.call_count == 1 and res["coverage"]["gaps"] == []


def test_uncovered_group_is_measured_on_supported_claims_only():
    # The only hinglish claim is unsupported, so hinglish still counts as uncovered.
    res, w, v = run(
        [draft(("a", ["e1"]), ("b", ["h1"])), draft(("a", ["e1"]), ("b", ["h1"]))],
        [[Verdict(index=0, supported=True), Verdict(index=1, supported=False, reason="no")],
         [Verdict(index=0, supported=True), Verdict(index=1, supported=False, reason="no")]],
    )
    assert w.call_args_list[1].kwargs["uncovered"] == ["hinglish"]
    assert res["coverage"]["gaps"] == ["hinglish"]


# --- sampling --------------------------------------------------------------------------


def _row(rid, lang, x):
    return {"review_id": rid, "text": rid, "gloss_en": rid, "rating": 1, "app_version": "1",
            "language": lang, "embedding": to_vector([x, 0.0])}


def _sample(rows, n=25):
    with patch.object(prds, "fetch_all", return_value=rows):
        return prds.sample_reviews(MagicMock(), 1, n)


def _english(count=40):
    # Symmetric around 0 so the centroid stays at 0 and distance = |x|.
    return [_row(f"e{k}", "en", s * 0.01 * (k // 2 + 1)) for k, s in
            zip(range(count), [1, -1] * (count // 2), strict=True)]


def test_close_non_english_review_gets_a_reserved_slot():
    rows = _english() + [_row("h_close", "hinglish", 0.14)]
    got = {r["review_id"]: r for r in _sample(rows)}
    assert "h_close" in got and got["h_close"]["close"] is True
    assert len(got) == 25 and all("language" in r for r in got.values())


def test_far_non_english_review_never_takes_a_slot():
    rows = _english() + [_row("h_far", "hinglish", 3.0)]
    got = {r["review_id"] for r in _sample(rows)}
    assert "h_far" not in got  # shifts the centroid but is far from every other review


def test_small_theme_flags_far_reviews_as_not_close():
    rows = _english(8) + [_row("h_far", "hinglish", 3.0)]
    got = {r["review_id"]: r["close"] for r in _sample(rows)}
    assert got["h_far"] is False  # in the sample (small theme) but never required for coverage
