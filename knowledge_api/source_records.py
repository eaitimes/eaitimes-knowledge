"""Read the existing collector's source records through a fixed SQL projection."""

from sqlalchemy import column, func, inspect, or_, select, table
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

_COLUMNS = (
    "id", "source_type", "source_name", "content_type", "content_category", "title",
    "content_summary", "url", "author_name", "language", "published_at", "created_at", "body",
)
_SOURCES = table("source_contents", *(column(name) for name in _COLUMNS))
MAX_SOURCE_OFFSET = 10_000
_PREVIEW_LIMITS = {"title": 500, "content_summary": 600, "url": 2048, "author_name": 200}
_FIELDS = tuple(
    func.substr(_SOURCES.c[name], 1, _PREVIEW_LIMITS[name]).label(name)
    if name in _PREVIEW_LIMITS else _SOURCES.c[name]
    for name in _COLUMNS if name != "body"
)


class SourceTableUnavailable(RuntimeError):
    """The connected database has no collector source table."""


async def _require_sources(conn: AsyncConnection) -> None:
    available = await conn.run_sync(lambda connection: inspect(connection).has_table(_SOURCES.name))
    if not available:
        raise SourceTableUnavailable


async def list_sources(
    engine: AsyncEngine, *, query: str = "", source_type: str = "", source_name: str = "",
    content_type: str = "", limit: int = 20, offset: int = 0,
) -> dict:
    statement = select(*_FIELDS)
    for field, value in (
        ("source_type", source_type), ("source_name", source_name), ("content_type", content_type),
    ):
        if value:
            statement = statement.where(_SOURCES.c[field] == value)
    if query:
        pattern = "%" + query.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"
        statement = statement.where(or_(
            _SOURCES.c.title.like(pattern, escape="!"),
            _SOURCES.c.content_summary.like(pattern, escape="!"),
        ))
    statement = (
        statement.order_by(_SOURCES.c.created_at.desc(), _SOURCES.c.id.desc())
        .offset(offset)
        .limit(limit + 1)
    )
    async with engine.connect() as conn:
        await _require_sources(conn)
        rows = (await conn.execute(statement)).mappings().all()
    end = offset + limit
    return {
        "items": [dict(row) for row in rows[:limit]],
        "limit": limit,
        "offset": offset,
        "next_offset": end if len(rows) > limit and end <= MAX_SOURCE_OFFSET else None,
    }


async def get_source(
    engine: AsyncEngine, source_id: str, *, offset: int = 0, limit: int = 4000,
) -> dict | None:
    body = _SOURCES.c.body
    length = func.length if engine.dialect.name == "sqlite" else func.char_length
    statement = select(
        *_FIELDS, func.substr(body, offset + 1, limit).label("text"),
        length(body).label("total_chars"),
    ).where(_SOURCES.c.id == source_id)
    async with engine.connect() as conn:
        await _require_sources(conn)
        row = (await conn.execute(statement)).mappings().first()
    if not row:
        return None
    end = offset + len(row["text"])
    return dict(row) | {
        "offset": offset,
        "next_offset": end if end < row["total_chars"] else None,
    }
