"""Curated knowledge snapshots; identity and visibility are server-owned."""

from __future__ import annotations

import hashlib
import json

from sqlalchemy import (
    Boolean,
    Column,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    case,
    func,
    or_,
    select,
)
from sqlalchemy.dialects.mysql import MEDIUMTEXT
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from knowledge_api.artifacts import ArtifactReader
from knowledge_api.search import question_terms, short_excerpt

metadata = MetaData()
_options = dict(mysql_charset="utf8mb4", mysql_collate="utf8mb4_unicode_ci")
_articles = Table(
    "knowledge_articles",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("source_job_id", String(64), unique=True),
    Column("title", String(500), nullable=False),
    Column("summary", Text, nullable=False),
    Column("is_public", Boolean, nullable=False),
    Column("created_at", String(64), nullable=False),
    Column("updated_at", String(64), nullable=False),
    Column("payload", Text().with_variant(MEDIUMTEXT(), "mysql"), nullable=False),
    Index("idx_knowledge_public_created", "is_public", "created_at", "id"),
    **_options,
)
_consumers = Table(
    "knowledge_consumers",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("name", String(200), nullable=False),
    Column("enabled", Boolean, nullable=False),
    Column("daily_limit", Integer, nullable=False),
    Column("minute_limit", Integer, nullable=False),
    Column("concurrency_limit", Integer, nullable=False),
    **_options,
)
_keys = Table(
    "knowledge_api_keys",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("consumer_id", String(64), nullable=False),
    Column("key_hash", String(64), unique=True, nullable=False),
    Column("revoked", Boolean, nullable=False),
    **_options,
)


class KnowledgeService:
    def __init__(self, engine: AsyncEngine, artifacts: ArtifactReader) -> None:
        self._engine = engine
        self._artifacts = artifacts

    @staticmethod
    def _article(row, admin: bool) -> dict:
        data = json.loads(row["payload"])
        public = {key: data[key] for key in ("source_urls", "publications")}
        public.update(
            {key: row[key] for key in ("id", "title", "summary", "created_at", "updated_at")}
        )
        if admin:
            public.update(data)
            public["source_job_id"] = row["source_job_id"]
            public["is_public"] = row["is_public"]
        return public

    async def get_article(self, article_id: str, *, admin: bool = False) -> dict | None:
        query = select(_articles).where(_articles.c.id == article_id)
        if not admin:
            query = query.where(_articles.c.is_public.is_(True))
        async with self._engine.connect() as conn:
            row = (await conn.execute(query)).mappings().first()
        return self._article(row, admin) if row else None

    async def list_articles(
        self, *, admin: bool = False, q: str = "", limit: int = 20, offset: int = 0
    ) -> list[dict]:
        if not 1 <= limit <= 20 or not 0 <= offset <= 100000 or len(q) > 500:
            raise ValueError("invalid search bounds")
        query = select(_articles)
        if not admin:
            query = query.where(_articles.c.is_public.is_(True))
        if q:
            pattern = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            query = query.where(
                or_(
                    _articles.c.title.like(pattern, escape="\\"),
                    _articles.c.summary.like(pattern, escape="\\"),
                )
            )
        query = (
            query.order_by(_articles.c.created_at.desc(), _articles.c.id.asc())
            .limit(limit)
            .offset(offset)
        )
        async with self._engine.connect() as conn:
            rows = (await conn.execute(query)).mappings().all()
        results = [self._article(row, admin) for row in rows]
        if not admin:
            for article in results:
                article["summary_truncated"] = len(article["summary"]) > 1000
                article["summary"] = article["summary"][:1000]
                article["source_url_count"] = len(article["source_urls"])
                article["publication_count"] = len(article["publications"])
                article["source_urls"] = article["source_urls"][:1]
                article["publications"] = article["publications"][:1]
        return results

    async def search_wechat_articles(self, question: str, *, limit: int = 10) -> list[dict]:
        if not 1 <= limit <= 10 or not 1 <= len(question.strip()) <= 200:
            raise ValueError("invalid reader search bounds")
        terms = question_terms(question)
        if not terms:
            return []
        matches = []
        weights = []
        for term, weight in terms.items():
            pattern = f"%{term}%"
            title = func.lower(_articles.c.title).like(pattern)
            summary = func.lower(_articles.c.summary).like(pattern)
            matches.extend((title, summary))
            weights.append(case((title, weight * 3), (summary, weight), else_=0))
        score = sum(weights).label("relevance")
        query = (
            select(
                _articles.c.id, _articles.c.title, _articles.c.summary, _articles.c.payload, score,
            )
            .where(
                _articles.c.is_public.is_(True),
                func.json_extract(_articles.c.payload, "$.publications[0].url").is_not(None),
                or_(*matches),
            )
            .order_by(score.desc(), _articles.c.created_at.desc(), _articles.c.id.asc())
            .limit(limit)
        )
        async with self._engine.connect() as conn:
            rows = (await conn.execute(query)).mappings().all()
        return [
            dict(
                id=row["id"],
                title=row["title"],
                summary=short_excerpt(row["summary"]),
                wechat_url=json.loads(row["payload"])["publications"][0]["url"],
            )
            for row in rows
        ]

    async def read_content(
        self, article_id: str, *, offset: int = 0, limit: int = 8000, admin: bool = False
    ) -> dict | None:
        if not 0 <= offset <= 1_000_000 or not 1 <= limit <= 8000:
            raise ValueError("invalid content bounds")
        article = await self.get_article(article_id, admin=True)
        if article is None or (not admin and not article["is_public"]):
            return None
        body = await self._artifacts.read(
            job_id=article["body_job_id"], artifact_id=article["body_artifact_id"]
        )
        # Recheck after object I/O: withdrawal must apply to each content call.
        current = await self.get_article(article_id, admin=True)
        if (
            current is None
            or (not admin and not current["is_public"])
            or current["body_artifact_id"] != article["body_artifact_id"]
        ):
            return None
        end = min(offset + limit, len(body))
        return dict(
            id=article_id,
            text=body[offset:end],
            offset=offset,
            next_offset=end if end < len(body) else None,
            total_chars=len(body),
        )

    async def list_consumers(self, *, limit: int = 100, offset: int = 0) -> list[dict]:
        if not 1 <= limit <= 1000 or not 0 <= offset <= 100000:
            raise ValueError("invalid consumer list bounds")
        async with self._engine.connect() as conn:
            return [
                dict(row)
                for row in (
                    await conn.execute(
                        select(_consumers).order_by(_consumers.c.id).limit(limit).offset(offset)
                    )
                ).mappings()
            ]

    async def authenticate(self, key: str) -> dict | None:
        if not key or len(key) > 256:
            return None
        digest = hashlib.sha256(key.encode()).hexdigest()
        async with self._engine.connect() as conn:
            record = (
                (
                    await conn.execute(
                        select(_keys).where(_keys.c.key_hash == digest, _keys.c.revoked.is_(False))
                    )
                )
                .mappings()
                .first()
            )
            if record is None:
                return None
            return await self._find_enabled_consumer(conn, record["consumer_id"])

    async def enabled_consumer(self, consumer_id: str) -> dict | None:
        async with self._engine.connect() as conn:
            return await self._find_enabled_consumer(conn, consumer_id)

    @staticmethod
    async def _find_enabled_consumer(conn: AsyncConnection, consumer_id: str) -> dict | None:
        result = await conn.execute(
            select(_consumers).where(
                _consumers.c.id == consumer_id, _consumers.c.enabled.is_(True)
            )
        )
        consumer = result.mappings().first()
        return dict(consumer) if consumer else None
