from creatorops import metrics


def test_summarize_basic():
    res = metrics.summarize([1000, 900, 1100, 950, 1050, 1000, 980, 1020, 970, 1030])
    assert res["ok"] is True
    assert res["source"] == "measured"
    assert res["count"] == 10
    assert abs(res["avg_likes"] - 1000.0) < 0.1
    assert abs(res["median_likes"] - 1000.0) < 0.1
    assert res["fragile"] is False


def test_summarize_viral_and_fragile():
    # 一条 23k 爆款把均赞拉高，中位很低 → fragile
    likes = [1003, 637, 794, 50, 136, 23000, 297, 227, 731, 400]
    res = metrics.summarize(likes, followers=61000)
    assert res["viral_rate"] > 0
    assert res["fragile"] is True
    assert res["er"] > 0


def test_summarize_insufficient_sample():
    res = metrics.summarize([10, 20, 30], min_posts=8)
    assert res["ok"] is False
    assert res["source"] == "unverified"


def test_summarize_views_skips_pinned():
    res = metrics.summarize_views([9_000_000] + [1000] * 10, skip_pinned=True)
    assert res["ok"] is True
    assert res["avg_views"] == 1000
