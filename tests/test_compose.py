from pathlib import Path

import pytest

from creatorops import compose

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def r():
    from creatorops.rules import load_rules

    return load_rules(ROOT / "rules")


@pytest.fixture(scope="module")
def rules(r):
    return r["compose"]


@pytest.fixture(scope="module")
def brand(r):
    return r["brand"]


GOOD_BODY = """Bonjour,

Je suis Tate, en charge des partenariats créateurs pour Rokid France. J'ai regardé vos tests PC et hardware — votre façon de casser une idée reçue en trente secondes est exactement l'angle qui marche pour les Rokid Glasses.

Seriez-vous disponible pour tester une paire et en faire une vidéo en décembre ou en janvier ?

Bien à vous,
Tate — Rokid France
"""


def test_good_body_passes(rules, brand):
    assert compose.validate(GOOD_BODY, rules, brand, channel="dm", lang="fr") == []


def test_two_questions_rejected(rules, brand):
    body = GOOD_BODY.replace("janvier ?", "janvier ? Et quel est votre tarif ?")
    violations = compose.validate(body, rules, brand, channel="dm", lang="fr")
    assert any("问句过多" in v for v in violations)


def test_no_question_rejected(rules, brand):
    body = GOOD_BODY.replace("janvier ?", "janvier.")
    violations = compose.validate(body, rules, brand, channel="dm", lang="fr")
    assert any("收尾提问" in v for v in violations)


def test_banned_phrase_rejected(rules, brand):
    body = GOOD_BODY.replace("une vidéo", "une vidéo gratuitement")
    violations = compose.validate(body, rules, brand, channel="dm", lang="fr")
    assert any("禁词" in v for v in violations)


def test_identity_redline_rejected(rules, brand):
    body = GOOD_BODY.replace("Rokid France", "Rokid headquarters")
    violations = compose.validate(body, rules, brand, channel="dm", lang="fr")
    assert any("身份红线" in v or "署名不符" in v for v in violations)


def test_missing_brand_word_rejected(rules, brand):
    body = GOOD_BODY.replace("Rokid France", "Stellaris").replace("Rokid Glasses", "les lunettes")
    violations = compose.validate(body, rules, brand, channel="dm", lang="fr")
    assert any("缺少必需表述" in v for v in violations)


def test_too_long_rejected(rules, brand):
    body = GOOD_BODY + ("x" * 1200)
    violations = compose.validate(body, rules, brand, channel="dm", lang="fr")
    assert any("超长" in v for v in violations)


def test_render_with_missing_var_raises():
    with pytest.raises(Exception):
        compose.render(ROOT / "templates", "first_touch.fr.j2", {})


def test_render_real_template(rules, brand):
    body = compose.render(
        ROOT / "templates",
        "first_touch.fr.j2",
        {
            "greeting": "Bonjour,",
            "sender_name": "Tate",
            "brand": "Rokid France",
            "evidence": "vos tests PC",
            "hook": "c'est l'angle qui marche.",
            "product_line": "Des lunettes à écran intégré, caméra 12 MP, POV mains libres.",
            "ask": "tester une paire en janvier",
            "signature": "Tate — Rokid France",
        },
    )
    assert compose.validate(body, rules, brand, channel="dm", lang="fr") == []
