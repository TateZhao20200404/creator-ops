"""话术路由：命中、档位收窄、缺变量提示。"""

from __future__ import annotations

import pytest

from creatorops import playbook as pb

PLAYBOOK = {
    "version": 1,
    "routes": [
        {"id": "ft_dm_fr", "stage": "first_touch", "channel": "dm", "lang": "fr", "tiers": [], "template": "a.j2", "vars": ["greeting", "ask"]},
        {"id": "ft_dm_fr_p0", "stage": "first_touch", "channel": "dm", "lang": "fr", "tiers": ["P0"], "template": "b.j2", "vars": ["greeting"]},
        {"id": "ft_email_fr", "stage": "first_touch", "channel": "email", "lang": "fr", "tiers": [], "template": "c.j2", "vars": []},
    ],
}


def test_route_plain_match():
    r = pb.route(PLAYBOOK, stage="first_touch", channel="dm", lang="fr")
    assert r["id"] == "ft_dm_fr"


def test_route_prefers_tier_specific_route():
    r = pb.route(PLAYBOOK, stage="first_touch", channel="dm", lang="fr", tier="P0")
    assert r["id"] == "ft_dm_fr_p0"
    # 档位不在 tiers 里就退回通用路由
    assert pb.route(PLAYBOOK, stage="first_touch", channel="dm", lang="fr", tier="P2")["id"] == "ft_dm_fr"


def test_route_channel_and_error():
    assert pb.route(PLAYBOOK, stage="first_touch", channel="email", lang="fr")["id"] == "ft_email_fr"
    with pytest.raises(pb.RouteError):
        pb.route(PLAYBOOK, stage="pricing_bridge", channel="dm", lang="fr")


def test_route_empty_playbook():
    with pytest.raises(pb.RouteError):
        pb.route({"routes": []}, stage="first_touch")


def test_missing_vars():
    r = pb.route(PLAYBOOK, stage="first_touch", channel="dm", lang="fr")
    assert pb.missing_vars(r, {"greeting": "Bonjour"}) == ["ask"]
    assert pb.missing_vars(r, {"greeting": "Bonjour", "ask": "en janvier ?"}) == []


def test_load_playbook_missing_file(tmp_path):
    data = pb.load_playbook(tmp_path / "nope.yaml")
    assert data["routes"] == []
