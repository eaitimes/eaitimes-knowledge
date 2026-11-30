from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

from fastapi import Depends
from redis.asyncio import Redis
from sqlalchemy import event
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from knowledge_api.artifacts import ArtifactReader
from knowledge_api.config import get_settings
from knowledge_api.limits import KnowledgeLimits
from knowledge_api.service import KnowledgeService


@dataclass
class KnowledgeRuntime:
    engine: AsyncEngine
    redis: Redis
    service: KnowledgeService
    limits: KnowledgeLimits

    async def close(self) -> None:
        try:
            await self.redis.aclose()
        finally:
            await self.engine.dispose()


def create_read_engine(database_url: str) -> AsyncEngine:
    url = make_url(database_url)
    backend = url.get_backend_name()
    options = {"pool_pre_ping": True}
    if backend == "sqlite":
        database = url.database
        if (
            not database
            or database in {":memory:", "file::memory:"}
            or url.query.get("mode") == "memory"
        ):
            raise ValueError("SQLite requires an existing knowledge database file")
        if not database.startswith("file:"):
            database = "file:" + quote(str(Path(database).resolve()), safe="/")
        url = url.set(database=database).update_query_dict({"mode": "ro", "uri": "true"})
    else:
        options.update(pool_recycle=1800, pool_timeout=5, connect_args={"connect_timeout": 5})
    engine = create_async_engine(url, **options)
    if backend == "sqlite":
        @event.listens_for(engine.sync_engine, "connect")
        def enforce_read_only(connection, _):
            cursor = connection.cursor()
            try:
                cursor.execute("PRAGMA query_only = ON")
            finally:
                cursor.close()
    return engine


@lru_cache
def get_runtime() -> KnowledgeRuntime:
    settings = get_settings()
    engine = create_read_engine(settings.knowledge_db_url.get_secret_value())
    redis = Redis.from_url(
        settings.knowledge_redis_url.get_secret_value(),
        socket_timeout=3,
        socket_connect_timeout=3,
    )
    return KnowledgeRuntime(
        engine=engine,
        redis=redis,
        service=KnowledgeService(engine, ArtifactReader(settings.knowledge_artifact_dir)),
        limits=KnowledgeLimits(
            redis,
            global_daily_limit=settings.knowledge_global_daily_limit,
            global_concurrency_limit=settings.knowledge_global_concurrency_limit,
        ),
    )


Runtime = Annotated[KnowledgeRuntime, Depends(get_runtime)]
