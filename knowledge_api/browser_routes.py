from typing import Annotated
from urllib.parse import urlencode, urlsplit

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, Field
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError

from knowledge_api.browser_sessions import SESSION_TTL, STATE_TTL, TOKEN_PATTERN, KnowledgeCliAuth
from knowledge_api.config import Settings, get_settings
from knowledge_api.lark import LarkOAuthClient
from knowledge_api.routes import bearer
from knowledge_api.runtime import Runtime

PREFIX = "/api/v1/knowledge/auth"
router = APIRouter(prefix=PREFIX, tags=["knowledge-cli-auth"])
_PRIVATE = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}
TokenParam = Annotated[str, Query(pattern=f"^{TOKEN_PATTERN}$")]


def _oauth(settings: Settings) -> tuple[LarkOAuthClient, str]:
    base = settings.knowledge_cli_public_url.rstrip("/")
    try:
        url = urlsplit(base)
        valid = bool(
            url.hostname and url.username is None and not any(c in base for c in "?#")
            and (url.scheme == "https" or (
                url.scheme == "http" and url.hostname in {"localhost", "127.0.0.1", "::1"}
            ))
        )
    except ValueError:
        valid = False
    if not (
        valid and settings.lark_app_id and settings.lark_app_secret.get_secret_value()
        and settings.knowledge_cli_lark_consumers
    ):
        raise HTTPException(503, "Knowledge browser login is not configured")
    return LarkOAuthClient(
        app_id=settings.lark_app_id,
        app_secret=settings.lark_app_secret.get_secret_value(),
        api_base_url=settings.lark_api_base_url,
        accounts_base_url=settings.lark_accounts_base_url,
    ), base + PREFIX + "/callback"


@router.get("/start")
async def start(
    runtime: Runtime,
    challenge: TokenParam,
    port: Annotated[int, Query(ge=1024, le=65535)],
    settings: Annotated[Settings, Depends(get_settings)],
):
    oauth, callback_url = _oauth(settings)
    try:
        state, provider_challenge = await KnowledgeCliAuth(runtime.redis).start(challenge, port)
    except RedisError as exc:
        raise HTTPException(503, "Knowledge login unavailable") from exc
    response = RedirectResponse(
        oauth.authorization_url(
            redirect_uri=callback_url, state=state, code_challenge=provider_challenge,
        ),
        status_code=302, headers=_PRIVATE,
    )
    secure = callback_url.startswith("https://")
    name = "__Host-fw_knowledge_cli" if secure else "fw_knowledge_cli"
    response.set_cookie(
        name, state, secure=secure, httponly=True, samesite="lax", max_age=STATE_TTL,
    )
    return response


@router.get("/callback")
async def callback(
    request: Request,
    runtime: Runtime,
    settings: Annotated[Settings, Depends(get_settings)],
    state: Annotated[str, Query(max_length=100)] = "",
    code: Annotated[str, Query(max_length=512)] = "",
):
    oauth, callback_url = _oauth(settings)
    secure = callback_url.startswith("https://")
    cookie_name = "__Host-fw_knowledge_cli" if secure else "fw_knowledge_cli"
    auth = KnowledgeCliAuth(runtime.redis)
    try:
        flow = await auth.finish_state(state, request.cookies.get(cookie_name, ""))
    except RedisError as exc:
        raise HTTPException(503, "Knowledge login unavailable") from exc
    if flow is None:
        raise HTTPException(400, "Invalid or expired knowledge login")
    params = {"error": "denied", "challenge": flow.challenge}
    if code:
        try:
            access = await oauth.exchange_code(
                code=code, redirect_uri=callback_url, code_verifier=flow.provider_verifier,
            )
            user = await oauth.get_user(access)
            consumer_id = settings.knowledge_cli_lark_consumers.get(user.open_id)
            if consumer_id and await runtime.service.enabled_consumer(consumer_id):
                params = {
                    "grant": await auth.grant(flow, user.open_id, consumer_id),
                    "challenge": flow.challenge,
                }
        except (httpx.HTTPError, RedisError, RuntimeError, SQLAlchemyError, ValueError):
            params["error"] = "unavailable"
    response = RedirectResponse(
        f"http://127.0.0.1:{flow.port}/callback?{urlencode(params)}",
        status_code=303, headers=_PRIVATE,
    )
    response.delete_cookie(cookie_name, secure=secure, httponly=True, samesite="lax")
    return response


class GrantInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    grant: str = Field(pattern=f"^{TOKEN_PATTERN}$")
    verifier: str = Field(pattern=f"^{TOKEN_PATTERN}$")


@router.post("/exchange")
async def exchange(
    data: GrantInput,
    runtime: Runtime,
    settings: Annotated[Settings, Depends(get_settings)],
):
    _oauth(settings)
    try:
        token = await KnowledgeCliAuth(runtime.redis).exchange(data.grant, data.verifier)
    except RedisError as exc:
        raise HTTPException(503, "Knowledge login unavailable") from exc
    if not token:
        raise HTTPException(401, "Invalid or expired knowledge login")
    return {"token": token, "expires_in": SESSION_TTL}


@router.post("/logout", status_code=204)
async def logout(request: Request, runtime: Runtime):
    credentials = await bearer(request)
    if credentials and len(credentials.credentials) <= 256:
        try:
            await KnowledgeCliAuth(runtime.redis).revoke(credentials.credentials)
        except RedisError as exc:
            raise HTTPException(503, "Knowledge login unavailable") from exc
    return Response(status_code=204, headers=_PRIVATE)
