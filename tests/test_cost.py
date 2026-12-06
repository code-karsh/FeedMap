import json

import pytest

from evals import cost

FAST, SMART, EMBED = "gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-embedding-001"


def obs(name, tin, tout, n=0, level="DEFAULT"):
    return {
        "name": name,
        "level": level,
        "usageDetails": {"input": tin, "output": tout},
        "input": json.dumps([{"id": str(i)} for i in range(n)]),
    }


def test_classification_cost_per_1000_reviews():
    # 2 calls x 30 reviews, 60,000 input + 6,000 output tokens in total
    data = [obs("classify", 30_000, 3_000, 30), obs("classify", 30_000, 3_000, 30)]
    r = cost.estimate(data, FAST, SMART, EMBED, 100, 0.25, usd_inr=100)
    # USD: 0.06M x 0.30 + 0.006M x 2.50 = 0.018 + 0.015 = 0.033 for 60 reviews
    assert r["classification"]["inr_per_1000_reviews"] == round(0.033 / 60 * 1000 * 100, 2)


def test_baseline_and_failed_calls_are_excluded():
    data = [
        obs("classify", 30_000, 3_000, 30),
        obs("classify-baseline", 99_999, 9_999, 30),
        obs("classify", 0, 0, 30, level="ERROR"),
    ]
    r = cost.estimate(data, FAST, SMART, EMBED, 100, 0.25, usd_inr=100)
    assert r["classification"]["calls"] == 1 and r["classification"]["reviews"] == 30


def test_embedding_estimate_and_headline():
    data = [obs("classify", 30_000, 0, 30)]
    r = cost.estimate(data, FAST, SMART, EMBED, gloss_chars_avg=400, embed_share=0.25, usd_inr=100)
    # 100 tokens a review x $0.15 per 1M x 0.25 embedded x 1000 reviews x 100 INR/USD
    assert r["embedding"]["inr_per_1000_reviews"] == round(100 / 1e6 * 0.15 * 0.25 * 1000 * 100, 2)
    total = r["classification"]["inr_per_1000_reviews"] + r["embedding"]["inr_per_1000_reviews"]
    assert r["headline_inr_per_1000_reviews"] == round(total, 2)


def test_prd_cost_shows_the_2027_price_rise():
    data = [obs("prd-write", 10_000, 2_000), obs("prd-verify", 10_000, 1_000)]
    r = cost.estimate(data, FAST, SMART, EMBED, 100, 0.25, usd_inr=100)
    assert r["prd"]["items"] == 1
    assert r["prd"]["inr_each_from_2027_01_01"] == pytest.approx(2 * r["prd"]["inr_each"], abs=0.01)
