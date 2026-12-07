"""PRD writer. Every claim cites review IDs; the verifier checks them (see verify.py)."""

import json
import os

from pydantic import BaseModel, Field

from pipeline.llm import generate_json

SECTIONS = ("problem", "evidence", "users_affected", "proposed_fix", "success_metric")
TITLES = {
    "problem": "Problem",
    "evidence": "Evidence",
    "users_affected": "Users affected",
    "proposed_fix": "Proposed fix",
    "success_metric": "Success metric",
}

WRITER_SYSTEM = """You write a short product requirements doc (PRD) for one theme of user \
feedback on an Indian consumer app. You are given reviews (original text and an English gloss).

Rules:
- Write claims only. Each claim is one sentence plus the ids of the reviews that support it.
- Every claim must cite at least one review id, taken ONLY from the reviews you were given.
- Only say what the cited reviews actually say. Do not invent numbers, causes, versions or \
features. Do not state counts or percentages: you cannot count from a sample.
- problem: what is going wrong or missing. evidence: what users say, with concrete details. \
users_affected: who is affected and when (only what reviews show). proposed_fix: what to \
build or change, tied to what the reviews ask for or complain about. success_metric: how to \
tell it is fixed, such as fewer complaints about X.
- 2 to 4 claims per section.
- Each review has a language tag. Prefer evidence that shows the problem across the language \
groups in the sample, but ONLY cite a review if it genuinely supports the claim about this \
theme. Never cite a review just to cover a language. If a language group has no review that \
supports a claim, say nothing about it.

Return JSON: {"problem": [{"text": ..., "review_ids": [...]}], "evidence": [...], \
"users_affected": [...], "proposed_fix": [...], "success_metric": [...]}"""


class Claim(BaseModel):
    text: str
    review_ids: list[str] = Field(min_length=1)


class PRDDraft(BaseModel):
    problem: list[Claim]
    evidence: list[Claim]
    users_affected: list[Claim]
    proposed_fix: list[Claim]
    success_metric: list[Claim]


# Language groups a PRD should show evidence from, when the theme has relevant reviews in them.
# "other" is not a language group (it is spam, other scripts and so on).
COVERAGE_GROUPS = ("en", "hinglish", "hi_latn", "hi_deva", "other_indic")
LANGUAGE_NAMES = {
    "en": "English",
    "hinglish": "Hinglish",
    "hi_latn": "romanized Hindi",
    "hi_deva": "Hindi (Devanagari)",
    "other_indic": "other Indian languages",
}


def language_coverage(claims: list[Claim], reviews: list[dict]) -> dict:
    """Which language groups the claims cite, against the groups that had a relevant review.

    A group is `required` only if the sample has a review of that language flagged `close`
    (near the theme's centre), so a far-away review never forces a weak citation. `gaps` are
    required groups with no cited review; they are recorded, never papered over.
    """
    by_id = {r["review_id"]: r for r in reviews}
    relevant = {
        r["language"]
        for r in reviews
        if r.get("language") in COVERAGE_GROUPS and r.get("close", True)
    }
    required = sorted(relevant, key=COVERAGE_GROUPS.index)
    cited_ids = {i for c in claims for i in c.review_ids if i in by_id}
    cited: dict[str, int] = {}
    for rid in cited_ids:
        lang = by_id[rid].get("language")
        if lang in COVERAGE_GROUPS:
            cited[lang] = cited.get(lang, 0) + 1
    return {
        "required": required,
        "cited": {g: cited[g] for g in COVERAGE_GROUPS if g in cited},
        "gaps": [g for g in required if g not in cited],
    }


def write_prd(
    theme: dict,
    reviews: list[dict],
    rejected: list[dict] | None = None,
    uncovered: list[str] | None = None,
    model: str | None = None,
) -> PRDDraft | None:
    """`rejected`: claims the verifier did not accept, as {claim, reason}, for the rewrite.
    `uncovered`: language groups with relevant reviews in the sample that no claim cites yet."""
    payload = {
        "theme": {"name": theme["name"], "description": theme.get("description")},
        "reviews": [
            {"id": r["review_id"], "text": r["text"], "english": r.get("gloss_en"),
             "rating": r["rating"], "language": r.get("language")}
            for r in reviews
        ],
    }
    notes = []
    if rejected:
        payload["rejected_claims"] = rejected
        notes.append(
            "A checker rejected these claims because the cited reviews do not support them. "
            "Fix or remove every rejected claim; keep the rest."
        )
    if uncovered:
        payload["uncovered_languages"] = [LANGUAGE_NAMES.get(g, g) for g in uncovered]
        payload["uncovered_language_tags"] = uncovered
        notes.append(
            "No claim cites reviews tagged with the languages in uncovered_language_tags. "
            "Keep every supported claim. Add a claim citing such a review ONLY if that review "
            "genuinely supports a point about this theme. If none does, leave it out: never "
            "force a weak citation."
        )
    if notes:
        payload["instruction"] = "Write the whole PRD again. " + " ".join(notes)
    return generate_json(
        PRDDraft,
        name="prd-rewrite" if notes else "prd-write",
        model=model or os.environ["GEMINI_MODEL_SMART"],
        system=WRITER_SYSTEM,
        prompt=json.dumps(payload, ensure_ascii=False),
    )


def clean_citations(draft: PRDDraft, valid_ids: set[str]) -> PRDDraft:
    """Drop cited ids that were not in the sample, then claims left with no citation."""
    out = {}
    for section in SECTIONS:
        kept = []
        for claim in getattr(draft, section):
            ids = [i for i in claim.review_ids if i in valid_ids]
            if ids:
                kept.append(Claim(text=claim.text, review_ids=ids))
        out[section] = kept
    return PRDDraft(**out)


def flatten(draft: PRDDraft) -> list[tuple[str, Claim]]:
    return [(s, c) for s in SECTIONS for c in getattr(draft, s)]


def render_markdown(
    theme: dict, sections: dict[str, list[Claim]], coverage: dict | None = None
) -> str:
    """Citations show the first 8 characters of each review id; full ids are in `claims`."""
    lines = [f"# {theme['name']}", ""]
    if theme.get("description"):
        lines += [f"_{theme['description']}_", ""]
    for s in SECTIONS:
        if not sections.get(s):
            continue
        lines += [f"## {TITLES[s]}", ""]
        for c in sections[s]:
            cites = ", ".join(f"[{i[:8]}]" for i in c.review_ids)
            lines.append(f"- {c.text} {cites}")
        lines.append("")
    scale = [f"{theme['volume']} reviews in this theme"]
    if theme.get("avg_rating") is not None:
        scale.append(f"average rating {theme['avg_rating']:.1f}")
    if theme.get("growth_14d") is not None:
        scale.append(f"14-day growth {theme['growth_14d']:+.0%}")
    lines.append(f"_Scale (from data, not a claim): {', '.join(scale)}._")
    if coverage and coverage.get("cited"):
        cited = ", ".join(
            f"{LANGUAGE_NAMES[g]} {n}" for g, n in coverage["cited"].items()
        )
        line = f"_Reviews cited by language (from data): {cited}."
        if coverage.get("gaps"):
            gaps = ", ".join(LANGUAGE_NAMES[g] for g in coverage["gaps"])
            line += f" No supported citation from: {gaps}."
        lines.append(line + "_")
    return "\n".join(lines) + "\n"
