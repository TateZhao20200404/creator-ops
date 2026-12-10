"""文风体检：只提示，不拦；每条规则单独可测。"""

from __future__ import annotations

from creatorops import style

CLEAN_FR = (
    "Bonjour Maxence,\n\n"
    "Merci pour la vidéo, je la regarde cet après-midi.\n\n"
    "Une chose avant la publication : peux-tu confirmer la date ?\n\n"
    "Tate"
)


def test_clean_text_has_no_warning():
    assert style.lint(CLEAN_FR, lang="fr") == []


def test_dash_spam():
    body = "Le lien — celui-là — marche. Il est prêt — vraiment."
    warns = style.lint(body, lang="fr")
    assert any("破折号" in w for w in warns)


def test_french_ai_phrase():
    body = "Bonjour,\n\nN'hésitez pas à me dire. Je me permets de revenir vers vous.\n\nTate"
    warns = style.lint(body, lang="fr")
    assert any("n'hésitez pas" in w.lower() for w in warns)
    assert any("je me permets de" in w.lower() for w in warns)


def test_list_dump_and_emoji():
    body = "Salut,\n\n- point un\n- point deux\n- point trois 🎉🔥\n\nTate"
    warns = style.lint(body, lang="fr")
    assert any("清单化" in w for w in warns)
    assert any("emoji" in w for w in warns)


def test_long_sentence():
    body = "Bonjour,\n\n" + ("Nous avons beaucoup de choses à dire sur ce projet et sur la façon dont nous travaillons ensemble " * 2) + "?\n\nTate"
    warns = style.lint(body, lang="fr")
    assert any("长句" in w for w in warns)


def test_not_x_but_y():
    body = "Ce n'est pas un simple test, c'est un vrai partenariat.\n\nTate"
    warns = style.lint(body, lang="fr")
    assert any("不是…而是" in w for w in warns)


def test_too_many_questions():
    body = "Bonjour,\n\nÇa va ? Tu as le temps ? On se parle demain ?\n\nTate"
    warns = style.lint(body, lang="fr")
    assert any("问句" in w for w in warns)


def test_closing_cliche():
    body = "Bonjour,\n\nJe t'envoie le lien.\n\nEn résumé, c'est prêt."
    warns = style.lint(body, lang="fr")
    assert any("结尾套话" in w for w in warns)


def test_signature_dash_is_not_dash_spam():
    body = "Bonjour,\n\nLe lien est pret, rien d'autre.\n\nTate — Rokid France"
    assert not any("破折号" in w for w in style.lint(body, lang="fr"))


def test_body_dashes_still_flagged():
    body = "Bonjour,\n\nUn truc — vraiment — utile.\n\nTate — Rokid France"
    assert any("破折号" in w for w in style.lint(body, lang="fr"))
