import pytest
from sqlalchemy import Column, MetaData, String, Table, Text, insert
from sqlalchemy.ext.asyncio import create_async_engine

from knowledge_api.source_records import SourceTableUnavailable, get_source, list_sources


@pytest.mark.asyncio
async def test_source_explorer_returns_bounded_records_and_distinguishes_missing_table():
    engine = create_async_engine("sqlite+aiosqlite://")
    metadata = MetaData()
    sources = Table(
        "source_contents", metadata,
        Column("id", String, primary_key=True),
        Column("source_type", String),
        Column("source_name", String),
        Column("content_type", String),
        Column("content_category", String),
        Column("title", Text),
        Column("content_summary", Text),
        Column("url", Text),
        Column("author_name", Text),
        Column("language", String),
        Column("published_at", String),
        Column("created_at", String),
        Column("body", Text),
        Column("payload", Text),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
    )
    row = {
        "id": "entry-1",
        "source_type": "wechat",
        "source_name": "具身纪元",
        "content_type": "article",
        "content_category": "news",
        "title": "100% 新的机器人",
        "content_summary": "简" * 900,
        "url": "https://mp.weixin.qq.com/s/example",
        "author_name": "测试作者",
        "language": "zh",
        "published_at": "2026-11-30T02:00:00+00:00",
        "created_at": "2026-11-30T02:00:00+00:00",
        "body": "机械手🙂" * 1000,
        "payload": '{"internal":"should not be read"}',
    }
    try:
        with pytest.raises(SourceTableUnavailable):
            await list_sources(engine)
        async with engine.begin() as conn:
            await conn.run_sync(metadata.create_all)
            await conn.execute(insert(sources), [
                row,
                {**row, "id": "entry-2", "source_type": "web", "title": "100x 新的机器人"},
            ])
        page = await list_sources(engine, limit=1)
        assert page["next_offset"] == 1
        assert page["items"][0]["id"] == "entry-2"
        assert not ({"body", "payload"} & page["items"][0].keys())
        filtered = await list_sources(engine, query="100%")
        assert [item["id"] for item in filtered["items"]] == ["entry-1"]
        assert len(filtered["items"][0]["content_summary"]) == 600
        selected = await list_sources(engine, source_type="wechat")
        assert len(selected["items"]) == 1
        assert selected["items"][0]["url"] == row["url"]
        record = await get_source(engine, "entry-1", offset=3, limit=20)
        assert record["text"] == row["body"][3:23]
        assert record["next_offset"] == 23 and record["total_chars"] == 4000
        assert "payload" not in record
        assert await get_source(engine, "missing") is None
    finally:
        await engine.dispose()
