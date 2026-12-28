import mimetypes
from contextlib import asynccontextmanager

import httpx
import psycopg
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from langgraph.checkpoint.postgres import PostgresSaver
from starlette.middleware.trustedhost import TrustedHostMiddleware

from api.auth import limiter
from api.auth import router as auth
from api.workspace import router as workspace
from common.config.settings import CONTROL, ROOT, VAULT, ZETA
from scripts.init_db import init
from utils.clients.db import db


@asynccontextmanager
async def lifespan(app):
    init()
    with PostgresSaver.from_conn_string(CONTROL) as saver:
        saver.setup()
    yield


app = FastAPI(title="ETL-Agent · 数据集成控制台", lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver", "api"])
app.include_router(auth, prefix="/api")
app.include_router(workspace, prefix="/api")


@app.exception_handler(RequestValidationError)
async def invalid(request: Request, exc):
    return JSONResponse(status_code=422, content={"detail": "请检查参数格式或填写必填项"})


@app.exception_handler(psycopg.errors.UniqueViolation)
async def duplicate(request: Request, exc):
    return JSONResponse(status_code=409, content={"detail": "记录已经存在"})


@app.get("/api/health/ready")
def health():
    result = {}

    def check(name, fn):
        try:
            result[name] = bool(fn())
        except Exception:
            result[name] = False

    def pg():
        with db() as c:
            return c.execute("SELECT 1").fetchone()

    check("PostgreSQL", pg)
    check("Redis", limiter.ping)
    check("Zeta", lambda: httpx.get(ZETA + "/overview", timeout=2).is_success)
    check("Vault", lambda: httpx.get(VAULT + "/v1/sys/health", timeout=2).is_success)
    for name in ["Worker", "Beat"]:
        check(name, lambda: limiter.get("etl:" + name))
    return result


if (ROOT / "frontend/dist/index.html").exists():
    # Windows 注册表可能将 .js 标为纯文本，浏览器会拒绝加载 ES 模块。
    mimetypes.add_type("text/javascript", ".js")
    app.mount("/", StaticFiles(directory=ROOT / "frontend/dist", html=True), name="console")
