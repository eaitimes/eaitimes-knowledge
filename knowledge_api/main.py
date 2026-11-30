import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from knowledge_api.artifacts import ArtifactUnavailable
from knowledge_api.browser_routes import router as browser_router
from knowledge_api.routes import admin_router, router
from knowledge_api.runtime import Runtime, get_runtime
from knowledge_api.service import metadata


@asynccontextmanager
async def lifespan(_: FastAPI):
    runtime = get_runtime()
    try:
        yield
    finally:
        try:
            await runtime.close()
        finally:
            get_runtime.cache_clear()


app = FastAPI(title="具身纪元知识库 API", version="0.2.0", lifespan=lifespan)
app.include_router(router)
app.include_router(browser_router)
app.include_router(admin_router)


@app.middleware("http")
async def private_response(request: Request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.exception_handler(SQLAlchemyError)
async def database_error(_: Request, __: SQLAlchemyError) -> JSONResponse:
    return JSONResponse({"detail": "Knowledge database unavailable"}, status_code=503)


@app.exception_handler(ArtifactUnavailable)
async def artifact_error(_: Request, __: ArtifactUnavailable) -> JSONResponse:
    return JSONResponse({"detail": "Article body unavailable"}, status_code=503)


@app.get("/healthz")
async def healthz():
    return {"status": "ok"}


@app.get("/readyz")
async def readyz(runtime: Runtime):
    try:
        async with asyncio.timeout(5):
            async with runtime.engine.connect() as conn:
                for table in metadata.tables.values():
                    await conn.execute(select(table).limit(0))
            ready = await runtime.redis.ping()
    except (SQLAlchemyError, RedisError, OSError, TimeoutError):
        ready = False
    if not ready:
        return JSONResponse({"status": "not_ready"}, status_code=503)
    return {"status": "ready"}
