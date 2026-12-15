import json

import pytest

from creatorops import lark


class FakeTransport:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, method, url, headers, payload):
        self.calls.append((method, url, headers, payload))
        body = self.responses.pop(0)
        return 200, json.dumps(body, ensure_ascii=False).encode("utf-8")


def client(fake):
    return lark.LarkClient(app_id="cli_x", app_secret="s", transport=fake)


def test_missing_credentials_raises():
    with pytest.raises(lark.LarkError):
        lark.LarkClient(app_id="", app_secret="")


def test_tenant_token_is_cached():
    fake = FakeTransport(
        [
            {"code": 0, "tenant_access_token": "t-abc", "expire": 7200},
            {"code": 0, "data": {"items": [{"chat_id": "oc_1", "name": "社群"}]}},
        ]
    )
    c = client(fake)
    assert c.tenant_token() == "t-abc"
    assert c.tenant_token() == "t-abc"
    assert len(fake.calls) == 1
    assert fake.calls[0][1].endswith("/open-apis/auth/v3/tenant_access_token/internal")


def test_list_chats_and_find_by_name():
    fake = FakeTransport(
        [
            {"code": 0, "tenant_access_token": "t-abc", "expire": 7200},
            {"code": 0, "data": {"items": [{"chat_id": "oc_1", "name": "社群"}, {"chat_id": "oc_2", "name": "客户群"}], "has_more": False}},
        ]
    )
    c = client(fake)
    chats = c.list_chats(page_size=10)
    assert [x["chat_id"] for x in chats["items"]] == ["oc_1", "oc_2"]
    assert "page_size=10" in fake.calls[1][1]

    fake2 = FakeTransport(
        [
            {"code": 0, "tenant_access_token": "t-abc", "expire": 7200},
            {"code": 0, "data": {"items": [{"chat_id": "oc_9", "name": "客户群"}], "has_more": False}},
        ]
    )
    c2 = client(fake2)
    hit = c2.find_chat_by_name("客户群")
    assert hit["chat_id"] == "oc_9"


def test_list_messages_and_message_text():
    fake = FakeTransport(
        [
            {"code": 0, "tenant_access_token": "t-abc", "expire": 7200},
            {
                "code": 0,
                "data": {
                    "items": [
                        {
                            "create_time": "1765000000000",
                            "msg_type": "text",
                            "sender": {"id": "ou_user"},
                            "body": {"content": json.dumps({"text": "你好，在吗"})},
                        }
                    ]
                },
            },
        ]
    )
    c = client(fake)
    data = c.list_messages("oc_1", page_size=5)
    assert data["items"][0]["msg_type"] == "text"
    assert lark.message_text(data["items"][0]) == "你好，在吗"
    assert "container_id=oc_1" in fake.calls[1][1]


def test_send_text_payload():
    fake = FakeTransport(
        [
            {"code": 0, "tenant_access_token": "t-abc", "expire": 7200},
            {"code": 0, "data": {"message_id": "om_1", "chat_id": "oc_1"}},
        ]
    )
    c = client(fake)
    res = c.send_text("chat_id", "oc_1", "Bonjour")
    assert res["message_id"] == "om_1"
    method, url, headers, payload = fake.calls[1]
    assert method == "POST"
    assert "receive_id_type=chat_id" in url
    assert headers["Authorization"] == "Bearer t-abc"
    body = json.loads(payload.decode("utf-8"))
    assert body["receive_id"] == "oc_1"
    assert body["msg_type"] == "text"
    assert json.loads(body["content"]) == {"text": "Bonjour"}


def test_api_error_raises():
    fake = FakeTransport(
        [
            {"code": 0, "tenant_access_token": "t-abc", "expire": 7200},
            {"code": 99991663, "msg": "token invalid"},
        ]
    )
    c = client(fake)
    with pytest.raises(lark.LarkError) as exc:
        c.list_chats()
    assert "99991663" in str(exc.value)


def test_env_file_loaded(tmp_path, monkeypatch):
    p = tmp_path / "lark.env"
    p.write_text('CREATOROPS_LARK_APP_ID="cli_env"\n# comment\nCREATOROPS_LARK_APP_SECRET=sec\n', encoding="utf-8")
    monkeypatch.delenv("CREATOROPS_LARK_APP_ID", raising=False)
    monkeypatch.delenv("CREATOROPS_LARK_APP_SECRET", raising=False)
    assert lark.load_env_file(p) is True
    import os

    assert os.environ["CREATOROPS_LARK_APP_ID"] == "cli_env"
    assert os.environ["CREATOROPS_LARK_APP_SECRET"] == "sec"
