import base64
import hashlib
import json
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import insert, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import create_async_engine

from knowledge_api.artifacts import ArtifactReader
from knowledge_api.config import Settings, get_settings
from knowledge_api.lark import LarkOAuthClient
from knowledge_api.main import app
from knowledge_api.runtime import create_read_engine, get_runtime
from knowledge_api.service import KnowledgeService, metadata

KEY = "fixture-reader-key"
ADMIN = "fixture-admin-auth"
READER_HEADERS = {"Authorization": "Bearer " + KEY}
ADMIN_HEADERS = {"Authorization": "Bearer " + ADMIN}
READER = "/api/v1/knowledge"
DASHBOARD = "/api/v1/dashboard/knowledge"


class Limits:
    async def acquire(self, **_):
        return "fixture-lease"

    async def release(self, *_):
        pass

    async def usage(self, *_):
        return {"used_today": 0}


class FakeRedis:
    available = True

    def __init__(self):
        self.values = {}

    async def ping(self):
        return self.available

    async def set(self, key, value, *, ex):
        self.values[key] = value.encode() if isinstance(value, str) else value

    async def get(self, key):
        return self.values.get(key)

    async def getdel(self, key):
        return self.values.pop(key, None)

    async def delete(self, key):
        return self.values.pop(key, None)


@pytest_asyncio.fixture
async def service(tmp_path):
    database = tmp_path / "knowledge.sqlite"
    setup = create_async_engine(f"sqlite+aiosqlite:///{database}")
    artifacts = tmp_path / "artifacts"
    directory = artifacts / "knowledge-public/art-test"
    directory.mkdir(parents=True)
    body = "这是正文😀".encode()
    (directory / "article.md").write_bytes(body)
    (directory / "metadata.json").write_text(
        json.dumps(
            {
                "id": "art-test",
                "job_id": "knowledge-public",
                "kind": "article_source",
                "size_bytes": len(body),
                "checksum_sha256": hashlib.sha256(body).hexdigest(),
                "storage_key": "knowledge-public/art-test/article.md",
            }
        )
    )
    payload = {
        "source_urls": ["https://example.com/article"],
        "publications": [{"account_name": "具身纪元", "url": "https://mp.weixin.qq.com/s/example"}],
        "body_job_id": "knowledge-public",
        "body_artifact_id": "art-test",
        "feishu_url": "https://example.feishu.cn/docx/private123",
        "visibility_actor_id": "private-actor",
    }
    articles = metadata.tables["knowledge_articles"]
    consumers = metadata.tables["knowledge_consumers"]
    keys = metadata.tables["knowledge_api_keys"]
    try:
        async with setup.begin() as conn:
            await conn.run_sync(metadata.create_all)
            await conn.execute(
                insert(articles),
                [
                    {
                        "id": identifier,
                        "title": title,
                        "summary": "第一句。第二句。第三句。第四句。",
                        "created_at": "2026-01-01T00:00:00+00:00",
                        "updated_at": "2026-01-01T00:00:00+00:00",
                        "payload": json.dumps(payload),
                        "is_public": identifier == "public",
                        "source_job_id": "internal-job-" + identifier,
                    }
                    for identifier, title in [("public", "灵巧手触觉"), ("private", "灵巧手内部稿")]
                ],
            )
            await conn.execute(
                insert(consumers).values(
                    id="consumer", name="test", enabled=True,
                    daily_limit=20, minute_limit=10, concurrency_limit=1,
                )
            )
            await conn.execute(
                insert(keys).values(
                    id="key", consumer_id="consumer", revoked=False,
                    key_hash=hashlib.sha256(KEY.encode()).hexdigest(),
                )
            )
        readonly_url = f"sqlite+aiosqlite:///{database}"
        engine = create_read_engine(readonly_url)
        settings = Settings(
            knowledge_db_url=readonly_url, knowledge_admin_token=ADMIN,
            lark_app_id="fixture", lark_app_secret="fixture-lark-secret",
            knowledge_cli_public_url="https://test",
            knowledge_cli_lark_consumers={"ou_reader": "consumer"},
        )
        redis = FakeRedis()
        runtime = SimpleNamespace(
            engine=engine, service=KnowledgeService(engine, ArtifactReader(artifacts)),
            limits=Limits(), redis=redis,
        )
        app.dependency_overrides[get_runtime] = lambda: runtime
        app.dependency_overrides[get_settings] = lambda: settings
        try:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="https://test"
            ) as client:
                yield client, runtime, setup, articles, artifacts
        finally:
            app.dependency_overrides.clear()
            await engine.dispose()
    finally:
        await setup.dispose()


@pytest.mark.asyncio
async def test_reader_uses_read_only_database_without_exposing_private_data(service):
    client, _, setup, articles, _ = service
    assert (await client.get(READER + "/articles")).status_code == 401
    private = await client.get(READER + "/articles/private", headers=READER_HEADERS)
    assert private.status_code == 404
    result = await client.post(
        READER + "/search", headers=READER_HEADERS, json={"question": "灵巧手"}
    )
    assert result.status_code == 200
    assert result.json() == {
        "items": [{
            "id": "public", "title": "灵巧手触觉", "summary": "第一句。第二句。第三句。",
            "wechat_url": "https://mp.weixin.qq.com/s/example",
        }]
    }
    response = await client.get(READER + "/articles/public", headers=READER_HEADERS)
    assert "feishu_url" not in response.json()
    assert "visibility_actor_id" not in response.json()
    assert response.headers["cache-control"] == "no-store"
    response = await client.get(READER + "/articles/public/content", headers=READER_HEADERS)
    assert response.json()["text"] == "这是正文😀"

    async with setup.begin() as conn:
        await conn.execute(
            update(articles).where(articles.c.id == "public").values(is_public=False)
        )
    response = await client.get(READER + "/articles/public/content", headers=READER_HEADERS)
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_admin_views_curated_records_without_mutation_routes(service):
    client, *_ = service
    assert (await client.get(DASHBOARD + "/articles", headers=READER_HEADERS)).status_code == 401
    response = await client.get(DASHBOARD + "/articles", headers=ADMIN_HEADERS)
    assert {row["id"] for row in response.json()["items"]} == {"public", "private"}
    assert (await client.post(DASHBOARD + "/articles", headers=ADMIN_HEADERS)).status_code == 405
    response = await client.get(DASHBOARD + "/consumers", headers=ADMIN_HEADERS)
    assert response.json()["items"][0]["id"] == "consumer"
    assert "key_hash" not in response.text
    assert (await client.get(DASHBOARD + "/sources")).status_code == 401
    assert (await client.get(DASHBOARD + "/sources", headers=READER_HEADERS)).status_code == 401
    assert (await client.get(DASHBOARD + "/sources", headers=ADMIN_HEADERS)).status_code == 404



@pytest.mark.asyncio
async def test_readiness_and_optional_artifact_failure(service):
    client, runtime, _, _, artifacts = service
    assert (await client.get("/healthz")).status_code == 200
    assert (await client.get("/readyz")).status_code == 200
    runtime.redis.available = False
    assert (await client.get("/readyz")).status_code == 503
    (artifacts / "knowledge-public/art-test/article.md").write_text("invalid checksum")
    result = await client.get(READER + "/articles/public/content", headers=READER_HEADERS)
    assert result.status_code == 503
    assert "filesystem" not in result.text


@pytest.mark.asyncio
async def test_cli_feishu_login_grant_uses_existing_consumer(service, monkeypatch):
    client, *_ = service
    prefix = READER + "/auth"
    verifier = "a" * 43
    digest = hashlib.sha256(verifier.encode()).digest()
    challenge = base64.urlsafe_b64encode(digest).decode().rstrip("=")

    async def exchange_code(_, **data):
        assert data["code"] == "provider-code"
        assert data["redirect_uri"] == "https://test" + prefix + "/callback"
        assert data["code_verifier"] != verifier
        return "provider-token"

    async def get_user(_, access_token):
        assert access_token == "provider-token"
        return SimpleNamespace(open_id="ou_reader")

    monkeypatch.setattr(LarkOAuthClient, "exchange_code", exchange_code)
    monkeypatch.setattr(LarkOAuthClient, "get_user", get_user)
    start = await client.get(prefix + "/start", params={"challenge": challenge, "port": 31234})
    assert start.status_code == 302
    assert "__Host-fw_knowledge_cli=" in start.headers["set-cookie"]
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    callback = await client.get(
        prefix + "/callback", params={"state": state, "code": "provider-code"}
    )
    assert callback.status_code == 303
    location = urlsplit(callback.headers["location"])
    assert location.netloc == "127.0.0.1:31234"
    grant = parse_qs(location.query)["grant"][0]
    exchanged = await client.post(prefix + "/exchange", json={"grant": grant, "verifier": verifier})
    assert exchanged.status_code == 200
    assert "no-store" == exchanged.headers["cache-control"]
    credentials = {"Authorization": "Bearer " + exchanged.json()["token"]}
    assert (await client.get(READER + "/usage", headers=credentials)).status_code == 200
    assert (await client.get(DASHBOARD + "/articles", headers=credentials)).status_code == 401
    assert (await client.post(prefix + "/logout", headers=credentials)).status_code == 204
    assert (await client.get(READER + "/usage", headers=credentials)).status_code == 401


@pytest.mark.asyncio
async def test_sqlite_open_without_a_database_file_does_not_create_it(tmp_path):
    missing = tmp_path / "missing knowledge.sqlite"
    engine = create_read_engine(f"sqlite+aiosqlite:///{missing}")
    try:
        with pytest.raises(OperationalError):
            async with engine.connect():
                pytest.fail("Unexpectedly opened a missing database")
        assert not missing.exists()
    finally:
        await engine.dispose()
