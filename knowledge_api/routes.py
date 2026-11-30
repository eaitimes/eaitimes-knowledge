from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from hmac import compare_digest
from time import monotonic
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi import Path as PathParam
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from redis.exceptions import RedisError

from knowledge_api.browser_sessions import SESSION_PREFIX, TOKEN_LENGTH, KnowledgeCliAuth
from knowledge_api.config import SettingsDep
from knowledge_api.limits import LimitExceeded, LimitsUnavailable
from knowledge_api.runtime import Runtime
from knowledge_api.source_records import (
    MAX_SOURCE_OFFSET,
    SourceTableUnavailable,
    get_source,
    list_sources,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/knowledge", tags=["knowledge"])
bearer = HTTPBearer(auto_error=False)
Credentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]


async def require_operator(settings: SettingsDep, credentials: Credentials) -> None:
    expected = settings.knowledge_admin_token.get_secret_value()
    provided = credentials.credentials if credentials else ""
    if not expected or not compare_digest(expected.encode(), provided.encode()):
        raise HTTPException(
            401, "Invalid operator credential", headers={"WWW-Authenticate": "Bearer"}
        )


admin_router = APIRouter(
    prefix="/api/v1/dashboard/knowledge",
    tags=["knowledge-admin"],
    dependencies=[Depends(require_operator)],
)


async def admitted(
    request: Request,
    response: Response,
    runtime: Runtime,
    credentials: Credentials,
    settings: SettingsDep,
) -> AsyncIterator[dict]:
    response.headers["Cache-Control"] = "no-store"
    token = credentials.credentials if credentials else ""
    consumer = None
    if 0 < len(token) <= 256:
        if token.startswith(SESSION_PREFIX) and len(token) == len(SESSION_PREFIX) + TOKEN_LENGTH:
            try:
                owner = await KnowledgeCliAuth(runtime.redis).owner(token)
            except RedisError as exc:
                raise HTTPException(503, "Knowledge login unavailable") from exc
            if owner:
                open_id, consumer_id = owner
                if settings.knowledge_cli_lark_consumers.get(open_id) == consumer_id:
                    consumer = await runtime.service.enabled_consumer(consumer_id)
        else:
            consumer = await runtime.service.authenticate(token)
    if consumer is None:
        raise HTTPException(
            401, "Invalid, expired or revoked credential", headers={"WWW-Authenticate": "Bearer"}
        )
    lease = None
    started = monotonic()
    try:
        lease = await runtime.limits.acquire(
            consumer_id=consumer["id"],
            daily_limit=consumer["daily_limit"],
            minute_limit=consumer["minute_limit"],
            concurrency_limit=consumer["concurrency_limit"],
            charge=request.scope["route"].path != "/api/v1/knowledge/usage",
        )
        # Always shorter than quota lease expiry, including artifact reads.
        async with asyncio.timeout(25):
            yield consumer
    except LimitExceeded as exc:
        raise HTTPException(
            429,
            exc.reason,
            headers={"Retry-After": str(exc.retry_after)},
        ) from exc
    except LimitsUnavailable as exc:
        raise HTTPException(503, "Quota service unavailable", headers={"Retry-After": "5"}) from exc
    except TimeoutError as exc:
        raise HTTPException(504, "Knowledge request timed out") from exc
    finally:
        if lease is not None:
            try:
                await runtime.limits.release(consumer["id"], lease)
            except LimitsUnavailable:
                logger.warning("knowledge lease release unavailable")
            logger.info(
                "knowledge_request consumer=%s route=%s elapsed_ms=%d",
                consumer["id"],
                request.scope.get("route").path,
                int((monotonic() - started) * 1000),
            )


Reader = Annotated[dict, Depends(admitted)]


def found(value):
    if value is None:
        raise HTTPException(404, "Article not found")
    return value


@router.get("/articles")
async def search_articles(
    runtime: Runtime,
    reader: Reader,
    q: Annotated[str, Query(max_length=200)] = "",
    limit: Annotated[int, Query(ge=1, le=20)] = 10,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
):
    items = await runtime.service.list_articles(q=q, limit=limit, offset=offset)
    return {"items": items, "offset": offset, "limit": limit}


@router.get("/articles/{article_id}")
async def get_article(article_id: str, runtime: Runtime, reader: Reader):
    return found(await runtime.service.get_article(article_id))


@router.get("/articles/{article_id}/content")
async def read_article(
    article_id: str,
    runtime: Runtime,
    reader: Reader,
    offset: Annotated[int, Query(ge=0, le=1000000)] = 0,
    limit: Annotated[int, Query(ge=1, le=8000)] = 4000,
):
    return found(await runtime.service.read_content(article_id, offset=offset, limit=limit))


@router.get("/usage")
async def usage(runtime: Runtime, reader: Reader):
    return {
        **await runtime.limits.usage(reader["id"]),
        "daily_limit": reader["daily_limit"],
        "minute_limit": reader["minute_limit"],
        "concurrency_limit": reader["concurrency_limit"],
    }


class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ReaderSearchInput(StrictInput):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    limit: int = Field(default=10, ge=1, le=10, strict=True)


@router.post("/search")
async def search_wechat_articles(body: ReaderSearchInput, runtime: Runtime, reader: Reader):
    return {
        "items": await runtime.service.search_wechat_articles(body.question, limit=body.limit)
    }


@admin_router.get("/articles")
async def admin_articles(
    runtime: Runtime,
    q: Annotated[str, Query(max_length=200)] = "",
    limit: Annotated[int, Query(ge=1, le=20)] = 20,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
):
    return {
        "items": await runtime.service.list_articles(admin=True, q=q, limit=limit, offset=offset),
        "limit": limit,
        "offset": offset,
    }


@admin_router.get("/consumers")
async def list_consumers(
    runtime: Runtime,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
):
    return {
        "items": await runtime.service.list_consumers(limit=limit, offset=offset),
        "limit": limit,
        "offset": offset,
    }


@admin_router.get("/articles/{article_id}")
async def admin_article(article_id: str, runtime: Runtime):
    return found(await runtime.service.get_article(article_id, admin=True))


@admin_router.get("/articles/{article_id}/content")
async def admin_content(
    article_id: str,
    runtime: Runtime,
    offset: Annotated[int, Query(ge=0, le=1000000)] = 0,
    limit: Annotated[int, Query(ge=1, le=8000)] = 4000,
):
    return found(
        await runtime.service.read_content(article_id, offset=offset, limit=limit, admin=True)
    )


@admin_router.get("/sources")
async def admin_sources(
    runtime: Runtime,
    q: Annotated[str, Query(max_length=200)] = "",
    source_type: Annotated[str, Query(max_length=32)] = "",
    source_name: Annotated[str, Query(max_length=128)] = "",
    content_type: Annotated[str, Query(max_length=32)] = "",
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0, le=MAX_SOURCE_OFFSET)] = 0,
):
    try:
        return await list_sources(
            runtime.engine, query=q.strip(), source_type=source_type.strip(),
            source_name=source_name.strip(), content_type=content_type.strip(),
            limit=limit, offset=offset,
        )
    except SourceTableUnavailable as exc:
        raise HTTPException(404, "Source table unavailable") from exc


@admin_router.get("/sources/{source_id}")
async def admin_source(
    source_id: Annotated[str, PathParam(min_length=1, max_length=64)],
    runtime: Runtime,
    offset: Annotated[int, Query(ge=0, le=10000000)] = 0,
    limit: Annotated[int, Query(ge=1, le=8000)] = 4000,
):
    try:
        source = await get_source(runtime.engine, source_id, offset=offset, limit=limit)
    except SourceTableUnavailable as exc:
        raise HTTPException(404, "Source table unavailable") from exc
    if source is None:
        raise HTTPException(404, "Source not found")
    return source
