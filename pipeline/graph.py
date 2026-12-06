"""LangGraph for one theme: write PRD -> verify -> (one rewrite -> verify) -> drop the rest."""

from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from pipeline.prd import SECTIONS, Claim, clean_citations, flatten, write_prd
from pipeline.verify import Verdict, verify_claims

MAX_REWRITES = 1


class State(TypedDict, total=False):
    theme: dict
    reviews: list[dict]
    pairs: list[tuple[str, Claim]]  # (section, claim) currently under review
    verdicts: list[Verdict]
    rewrites: int
    skip_verify: bool
    failed: bool
    draft_total: int  # first draft, before the verifier
    draft_supported: int
    rewrite_total: int  # after the rewrite, before dropping
    rewrite_supported: int
    sections: dict[str, list[Claim]]  # final: only claims the verifier accepted


def _valid_ids(state: State) -> set[str]:
    return {r["review_id"] for r in state["reviews"]}


def write(state: State) -> State:
    draft = write_prd(state["theme"], state["reviews"])
    if draft is None:
        return {"failed": True}
    pairs = flatten(clean_citations(draft, _valid_ids(state)))
    return {"pairs": pairs, "failed": not pairs, "rewrites": 0}


def verify(state: State) -> State:
    by_id = {r["review_id"]: r for r in state["reviews"]}
    verdicts = verify_claims([c for _, c in state["pairs"]], by_id)
    ok = sum(v.supported for v in verdicts)
    if state["rewrites"] == 0:
        return {"verdicts": verdicts, "draft_total": len(verdicts), "draft_supported": ok}
    return {"verdicts": verdicts, "rewrite_total": len(verdicts), "rewrite_supported": ok}


def rewrite(state: State) -> State:
    rejected = [
        {"claim": c.text, "reason": v.reason}
        for (_, c), v in zip(state["pairs"], state["verdicts"], strict=True)
        if not v.supported
    ]
    draft = write_prd(state["theme"], state["reviews"], rejected=rejected)
    if draft is None:  # keep what we have; unsupported claims get dropped
        return {"rewrites": state["rewrites"] + 1, "skip_verify": True}
    pairs = flatten(clean_citations(draft, _valid_ids(state)))
    return {"pairs": pairs, "rewrites": state["rewrites"] + 1}


def finalize(state: State) -> State:
    sections: dict[str, list[Claim]] = {s: [] for s in SECTIONS}
    for (section, claim), v in zip(state["pairs"], state["verdicts"], strict=True):
        if v.supported:
            sections[section].append(claim)
    return {"sections": sections, "failed": not any(sections.values())}


def after_write(state: State) -> str:
    return "end" if state.get("failed") else "verify"


def after_verify(state: State) -> str:
    unsupported = any(not v.supported for v in state["verdicts"])
    return "rewrite" if unsupported and state["rewrites"] < MAX_REWRITES else "finalize"


def after_rewrite(state: State) -> str:
    return "finalize" if state.get("skip_verify") else "verify"


def build_graph():
    g = StateGraph(State)
    for name, fn in [("write", write), ("verify", verify), ("rewrite", rewrite),
                     ("finalize", finalize)]:
        g.add_node(name, fn)
    g.add_edge(START, "write")
    g.add_conditional_edges("write", after_write, {"verify": "verify", "end": END})
    g.add_conditional_edges("verify", after_verify, {"rewrite": "rewrite", "finalize": "finalize"})
    g.add_conditional_edges("rewrite", after_rewrite, {"verify": "verify", "finalize": "finalize"})
    g.add_edge("finalize", END)
    return g.compile()


def run_theme(theme: dict, reviews: list[dict]) -> State:
    return build_graph().invoke({"theme": theme, "reviews": reviews})

