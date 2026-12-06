"""Verifier: checks each PRD claim against only the reviews it cites."""

import json
import os

from pydantic import BaseModel

from pipeline.llm import generate_json
from pipeline.prd import Claim

VERIFIER_SYSTEM = """You are a strict fact checker. For each claim you get the claim text and \
the reviews it cites (original text and English gloss). Decide whether the cited reviews \
support the claim.

supported = true only if the cited reviews, taken together, directly say or clearly imply \
everything the claim states, including any specifics. If the claim adds details, causes, \
numbers or scope the reviews do not mention, or the cited reviews are about something else, \
supported = false. Proposed fixes and success metrics are supported when they directly \
address what the cited reviews complain about or ask for.

Return JSON: {"verdicts": [{"index": 0, "supported": true, "reason": "short reason"}]} \
with one verdict per claim index."""


class Verdict(BaseModel):
    index: int
    supported: bool
    reason: str = ""


class Verdicts(BaseModel):
    verdicts: list[Verdict]


def verify_claims(
    claims: list[Claim], reviews_by_id: dict[str, dict], model: str | None = None
) -> list[Verdict]:
    """One verdict per claim, in order. A missing verdict or a failed call means unsupported."""
    if not claims:
        return []
    payload = [
        {
            "index": i,
            "claim": c.text,
            "cited_reviews": [
                {"id": rid, "text": reviews_by_id[rid]["text"],
                 "english": reviews_by_id[rid].get("gloss_en")}
                for rid in c.review_ids
                if rid in reviews_by_id
            ],
        }
        for i, c in enumerate(claims)
    ]
    out = generate_json(
        Verdicts,
        name="prd-verify",
        model=model or os.environ["GEMINI_MODEL_SMART"],
        system=VERIFIER_SYSTEM,
        prompt=json.dumps(payload, ensure_ascii=False),
    )
    by_index = {v.index: v for v in out.verdicts} if out else {}
    return [
        by_index.get(i, Verdict(index=i, supported=False, reason="no verdict returned"))
        for i in range(len(claims))
    ]
