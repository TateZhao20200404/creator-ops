from pathlib import Path

import pytest

from creatorops import rules

RULES_DIR = Path(__file__).resolve().parents[1] / "rules"


@pytest.fixture(scope="module")
def r():
    return rules.load_rules(RULES_DIR)


def test_band_boundaries(r):
    assert rules.score({"relevance": 5, "authenticity": 5, "audience": 4, "price_band": 3, "health": 3}, r)["total"] == 20
    cases = [
        (16, "P0"),
        (15, "P1"),
        (12, "P1"),
        (11, "P2"),
        (8, "P2"),
        (7, "P3"),
    ]
    for total, tier in cases:
        # 用 relevance 承载总分（上限 5 不适用，这里直接调 tier_for）
        assert rules.tier_for(total, r["scoring"]["bands"]) == tier


def test_missing_dims_score_zero_and_flagged(r):
    res = rules.score({"relevance": 4, "audience": 3}, r)
    assert res["total"] == 7
    assert res["tier"] == "P3"
    assert set(res["missing"]) == {"authenticity", "price_band", "health"}


def test_veto_forces_p3(r):
    res = rules.score(
        {"relevance": 5, "authenticity": 5, "audience": 4, "price_band": 3, "health": 3},
        r,
        veto=["pure_repost"],
    )
    assert res["total"] == 20
    assert res["tier"] == "P3"
    assert any("一票否决" in x for x in res["reasons"])


def test_escalate_bumps_p2_to_p1(r):
    res2 = rules.score(
        {"relevance": 3, "authenticity": 3, "audience": 2, "price_band": 1, "health": 2},
        r,
        escalate=["direct_ask"],
    )
    assert res2["total"] == 11
    assert res2["tier"] == "P1"


def test_dim_out_of_range(r):
    with pytest.raises(ValueError):
        rules.score({"relevance": 9}, r)


def test_unknown_veto_id(r):
    with pytest.raises(ValueError):
        rules.score({}, r, veto=["made_up"])
