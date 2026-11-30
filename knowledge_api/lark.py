from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

import httpx


@dataclass(frozen=True)
class LarkOAuthUser:
    open_id: str
    union_id: str
    tenant_key: str
    name: str
    en_name: str
    avatar_url: str


class LarkOAuthClient:
    def __init__(
        self,
        *,
        app_id: str,
        app_secret: str,
        api_base_url: str,
        accounts_base_url: str,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._app_id = app_id
        self._app_secret = app_secret
        self._api_base_url = api_base_url.rstrip("/")
        self._accounts_base_url = accounts_base_url.rstrip("/")
        self._client = client

    def authorization_url(
        self, *, redirect_uri: str, state: str, code_challenge: str = "",
    ) -> str:
        if not self._app_id or not self._app_secret:
            raise RuntimeError("未配置 LARK_APP_ID/LARK_APP_SECRET")
        params = {
            "client_id": self._app_id,
            "response_type": "code",
            "redirect_uri": redirect_uri,
            "state": state,
        }
        if code_challenge:
            params.update(code_challenge=code_challenge, code_challenge_method="S256")
        return f"{self._accounts_base_url}/open-apis/authen/v1/authorize?{urlencode(params)}"

    async def exchange_code(self, *, code: str, redirect_uri: str, code_verifier: str = "") -> str:
        owns_client = self._client is None
        client = self._client or httpx.AsyncClient(timeout=30)
        try:
            params = {
                "grant_type": "authorization_code",
                "client_id": self._app_id,
                "client_secret": self._app_secret,
                "code": code,
                "redirect_uri": redirect_uri,
            }
            if code_verifier:
                params["code_verifier"] = code_verifier
            response = await client.post(f"{self._accounts_base_url}/oauth/v3/token", json=params)
            payload = self._payload(response)
            access_token = str(payload.get("access_token") or "")
            if not access_token:
                raise RuntimeError("飞书 OAuth 响应缺少 access_token")
            return access_token
        finally:
            if owns_client:
                await client.aclose()

    async def get_user(self, access_token: str) -> LarkOAuthUser:
        owns_client = self._client is None
        client = self._client or httpx.AsyncClient(timeout=30)
        try:
            response = await client.get(
                f"{self._api_base_url}/authen/v1/user_info",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            data = self._payload(response).get("data", {})
            if not isinstance(data, dict) or not data.get("open_id"):
                raise RuntimeError("飞书用户信息响应缺少 open_id")
            return LarkOAuthUser(
                open_id=str(data["open_id"]),
                union_id=str(data.get("union_id") or ""),
                tenant_key=str(data.get("tenant_key") or ""),
                name=str(data.get("name") or ""),
                en_name=str(data.get("en_name") or ""),
                avatar_url=str(data.get("avatar_url") or ""),
            )
        finally:
            if owns_client:
                await client.aclose()

    @staticmethod
    def _payload(response: httpx.Response) -> dict[str, Any]:
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise RuntimeError("飞书 OAuth 返回了无效响应")
        if int(payload.get("code") or 0) != 0 or payload.get("error"):
            message = payload.get("error_description") or payload.get("msg") or "unknown error"
            raise RuntimeError(f"飞书 OAuth 调用失败: {message}")
        return payload
