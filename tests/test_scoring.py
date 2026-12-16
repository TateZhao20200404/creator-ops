from pathlib import Path

import pytest

from creatorops import rules

RULES_DIR = Path(__file__).resolve().parents[1] / "rules"

FULL = {"relevance": 5, "authenticity": 5, "audience": 4, "price_band": 3, "health": 3, "tier_level": 4}


@pytest.fixture(scope="module")
def r():
    return rules.load_rules(RULES_DIR)


def test_max_total_is_six_dims(r):
    assert rules.max_total(r["scoring"]) == 24


def test_band_boundaries(r):
    # 定档按得分率：0.80 / 0.60 / 0.40（满分 24）
    assert rules.score(FULL, r)["total"] == 24
    cases = [
        (24, "P0"),  # 1.000
        (20, "P0"),  # 0.833
        (19, "P1"),  # 0.792
        (15, "P1"),  # 0.625
        (14, "P2"),  # 0.583
        (10, "P2"),  # 0.417
        (9, "P3"),  # 0.375
        (0, "P3"),
    ]
    for total, tier in cases:
        assert rules.tier_for(total / 24, r["scoring"]["bands"]) == tier, total


def test_missing_dims_score_zero_and_flagged(r):
    res = rules.score({"relevance": 4, "audience": 3}, r)
    assert res["total"] == 7
    assert res["max_total"] == 24
    assert res["tier"] == "P3"
    assert set(res["missing"]) == {"authenticity", "price_band", "health", "tier_level"}


def test_tier_level_counts_separately(r):
    base = {"relevance": 4, "authenticity": 4, "audience": 3, "price_band": 2, "health": 2}  # 15 / 20
    low = rules.score({**base, "tier_level": 0}, r)
    high = rules.score({**base, "tier_level": 4}, r)
    assert high["total"] - low["total"] == 4
    assert high["ratio"] > low["ratio"]


def test_veto_forces_p3(r):
    res = rules.score(FULL, r, veto=["pure_repost"])
    assert res["total"] == 24
    assert res["tier"] == "P3"
    assert any("一票否决" in x for x in res["reasons"])


def test_escalate_bumps_p2_to_p1(r):
    res2 = rules.score(
        {"relevance": 3, "authenticity": 3, "audience": 2, "price_band": 1, "health": 2, "tier_level": 0},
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


def test_brand_falls_back_to_example(tmp_path):
    (tmp_path / "brand.example.yaml").write_text(
        "brand:\n  display: 'Demo'\n", encoding="utf-8"
    )
    assert rules.load_brand(tmp_path)["display"] == "Demo"


def test_median_gate_respects_tiers(r):
    s = r["scoring"]
    assert rules.median_gate(4000, s)["tier"] == "P0"
    assert rules.median_gate(1500, s)["tier"] == "P1"
    assert rules.median_gate(600, s)["tier"] == "P2"
    assert rules.median_gate(599, s)["tier"] == "P3"
    assert rules.median_gate(None, s) is None


def test_median_gate_caps_tier_down_only(r):
    s = r["scoring"]
    tier, note = rules.apply_median_gate("P0", 1046, s)
    assert tier == "P2" and "未达 P0 门槛" in note
    tier, note = rules.apply_median_gate("P1", 3491, s)
    assert tier == "P1" and note is None
    tier, note = rules.apply_median_gate("P3", 5000, s)
    assert tier == "P3" and note is None
