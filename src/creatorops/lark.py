"""Lark（飞书 / Lark）通道：走 Open API 读会话列表、读消息、发文本消息。

设计取舍：
- 只用标准库（urllib），不新增依赖；
- 凭据不进仓库：从环境变量读，或读本地 `~/.creatorops/lark.env`（KEY=VALUE 每行一条）；
  该文件在仓库之外，`.env` 也已在 `.gitignore` 里；
- 发送是显式动作：CLI 的 `lark send` 要求带 `--confirm`，否则只打印预览并退出（返回码 2）。
  这与工具里「不自动发送」的硬约束一致：调用者必须自己决定发，工具不替他决定；
- 只做 Open API 能确认的事：token 缓存带过期余量，错误码原样抛出，不做「发成功了」的猜测。
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

DEFAULT_BASE = "https://open.larksuite.com"
ENV_FILE = Path(
    os.environ.get("CREATOROPS_LARK_ENV", str(Path.home() / ".creatorops" / "lark.env"))
)

Transport = Callable[[str, str, dict[str, str], bytes | None], tuple[int, bytes]]


class LarkError(RuntimeError):
    """Open API 返回非 0 code，或网络 / 凭据问题。"""


def load_env_file(path: Path | None = None) -> bool:
    """把 `KEY=VALUE` 文件读进 os.environ（不覆盖已有环境变量）。返回是否读到了文件。"""

    p = path or ENV_FILE
    if not p.exists():
        return False
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value
    return True


def _urllib_transport(
    method: str, url: str, headers: dict[str, str], payload: bytes | None
) -> tuple[int, bytes]:
    req = urllib.request.Request(url, data=payload, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:  # noqa: S310 - 固定 https base
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:  # 4xx/5xx 的响应体里通常也有 code/msg
        return exc.code, exc.read()
    except urllib.error.URLError as exc:
        raise LarkError(f"连不上 Lark Open API：{exc.reason}") from exc


@dataclass
class LarkClient:
    """最小可用的 Lark 客户端：token、会话、消息、发文本。"""

    app_id: str
    app_secret: str
    base: str = DEFAULT_BASE
    transport: Transport | None = None
    _token: str | None = field(default=None, init=False, repr=False)
    _token_exp: float = field(default=0.0, init=False, repr=False)

    def __post_init__(self) -> None:
        self.base = self.base.rstrip("/")
        if not self.app_id or not self.app_secret:
            raise LarkError(
                "缺 Lark 凭据：设置环境变量 CREATOROPS_LARK_APP_ID / CREATOROPS_LARK_APP_SECRET，"
                f"或写到 {ENV_FILE}（每行 KEY=VALUE）"
            )
        if self.transport is None:
            self.transport = _urllib_transport

    # ---- token ----
    def tenant_token(self, force: bool = False) -> str:
        if not force and self._token and time.time() < self._token_exp - 60:
            return self._token
        data = self._call(
            "POST",
            "/open-apis/auth/v3/tenant_access_token/internal",
            body={"app_id": self.app_id, "app_secret": self.app_secret},
            auth=False,
        )
        token = data.get("tenant_access_token")
        if not token:
            raise LarkError("token 响应里没有 tenant_access_token")
        self._token = token
        self._token_exp = time.time() + int(data.get("expire", 7200))
        return token

    # ---- 底层调用 ----
    def _call(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
        auth: bool = True,
    ) -> dict[str, Any]:
        url = self.base + path
        if params:
            clean = {k: v for k, v in params.items() if v is not None and v != ""}
            if clean:
                url += "?" + urllib.parse.urlencode(clean)
        headers = {"Content-Type": "application/json; charset=utf-8"}
        if auth:
            headers["Authorization"] = f"Bearer {self.tenant_token()}"
        payload = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
        status, raw = self.transport(method, url, headers, payload)  # type: ignore[misc]
        try:
            data = json.loads(raw.decode("utf-8") or "{}")
        except json.JSONDecodeError:
            raise LarkError(f"Lark 返回了非 JSON（HTTP {status}）：{raw[:200]!r}") from None
        code = data.get("code")
        if code not in (0, None):
            msg = data.get("msg", "")
            raise LarkError(f"Lark API 错误 code={code} msg={msg}（{method} {path}）")
        if status >= 400:
            raise LarkError(f"Lark HTTP {status}（{method} {path}）")
        return data

    # ---- 业务 ----
    def ping(self) -> dict[str, Any]:
        """取 token 并拉一次会话列表，确认凭据和 im 权限都通。"""

        data = self.list_chats(page_size=1)
        return {"token": "ok", "chats_visible": len(data.get("items", []))}

    def list_chats(
        self, page_size: int = 50, page_token: str | None = None
    ) -> dict[str, Any]:
        data = self._call(
            "GET",
            "/open-apis/im/v1/chats",
            params={
                "page_size": page_size,
                "page_token": page_token,
                "sort_type": "ByCreateTimeAsc",
            },
        )
        return data.get("data", {})

    def find_chat_by_name(self, name: str, pages: int = 5) -> dict[str, Any] | None:
        token: str | None = None
        for _ in range(pages):
            data = self.list_chats(page_size=100, page_token=token)
            for item in data.get("items", []):
                if item.get("name") == name:
                    return item
            if not data.get("has_more"):
                break
            token = data.get("page_token")
        return None

    def list_messages(
        self,
        chat_id: str,
        page_size: int = 20,
        page_token: str | None = None,
        start_time: str | None = None,
        end_time: str | None = None,
    ) -> dict[str, Any]:
        data = self._call(
            "GET",
            "/open-apis/im/v1/messages",
            params={
                "container_id_type": "chat",
                "container_id": chat_id,
                "sort_type": "ByCreateTimeDesc",
                "page_size": page_size,
                "page_token": page_token,
                "start_time": start_time,
                "end_time": end_time,
            },
        )
        return data.get("data", {})

    def send_text(self, receive_id_type: str, receive_id: str, text: str) -> dict[str, Any]:
        """发一条纯文本消息。receive_id_type: chat_id / open_id / user_id / email / union_id。"""

        data = self._call(
            "POST",
            "/open-apis/im/v1/messages",
            params={"receive_id_type": receive_id_type},
            body={
                "receive_id": receive_id,
                "msg_type": "text",
                "content": json.dumps({"text": text}, ensure_ascii=False),
            },
        )
        return data.get("data", {})


def from_env() -> LarkClient:
    load_env_file()
    return LarkClient(
        app_id=os.environ.get("CREATOROPS_LARK_APP_ID", ""),
        app_secret=os.environ.get("CREATOROPS_LARK_APP_SECRET", ""),
        base=os.environ.get("CREATOROPS_LARK_BASE", DEFAULT_BASE),
    )


def message_text(msg: dict[str, Any]) -> str:
    """从一条 message 里尽量抽出可读文本；抽不出就原样返回 content。"""

    body = msg.get("body") or {}
    content = body.get("content") or ""
    try:
        obj = json.loads(content)
    except (json.JSONDecodeError, TypeError):
        return str(content)
    if isinstance(obj, dict):
        if "text" in obj:
            return str(obj["text"])
        if "content" in obj and isinstance(obj["content"], list):
            parts: list[str] = []
            for block in obj["content"]:
                if isinstance(block, list):
                    for el in block:
                        if isinstance(el, dict) and el.get("tag") == "text":
                            parts.append(str(el.get("text", "")))
            if parts:
                return " ".join(parts)
    return str(content)


def format_message(msg: dict[str, Any]) -> str:
    ts = msg.get("create_time", "")
    if ts.isdigit() and len(ts) == 13:
        ts = time.strftime("%Y-%m-%d %H:%M", time.localtime(int(ts) / 1000))
    sender = (msg.get("sender") or {}).get("id", "")
    kind = msg.get("msg_type", "")
    return f"{ts}  [{kind}]  {sender}  {message_text(msg)}"
