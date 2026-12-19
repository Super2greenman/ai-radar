import logging
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Event, Thread

from app.api import items, runs, topics
from app.api.common import require_user
from app.config import cfg
from app.db import seed
from app.models import uid
from app.workers.runner import local_loop
from fastapi import Depends, FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from starlette.exceptions import HTTPException as StarletteError


@asynccontextmanager
async def lifespan(app):
    seed()
    stop = Event()
    if cfg.queue_mode == "local":
        Thread(target=local_loop, args=(stop,), daemon=True).start()
    yield
    stop.set()


app = FastAPI(title="AI Radar", version="1.0", lifespan=lifespan)


@app.middleware("http")
async def trace(request, call_next):
    request.state.request_id = uid()
    try:
        r = await call_next(request)
    except Exception as exc:
        logging.error(
            "request=%s type=%s", request.state.request_id, type(exc).__name__
        )
        r = error(request, HTTPException(500, "处理失败，请检查服务日志"))
    r.headers["X-Request-ID"] = request.state.request_id
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Referrer-Policy"] = "no-referrer"
    r.headers["Cache-Control"] = "no-store"
    return r


@app.exception_handler(StarletteError)
def error(request, exc):
    return JSONResponse(
        dict(
            code=str(exc.status_code),
            message=exc.detail,
            request_id=request.state.request_id,
        ),
        status_code=exc.status_code,
    )


@app.exception_handler(ValidationError)
@app.exception_handler(RequestValidationError)
def invalid(request, exc):
    return error(
        request,
        HTTPException(
            422,
            "参数有误，请检查 "
            + str(exc.errors()[0]["loc"][-1] if exc.errors()[0]["loc"] else "输入"),
        ),
    )


@app.get("/health")
def health():
    return {"status": "ok"}


for module in [topics, items, runs]:
    app.include_router(
        module.router, prefix="/api/v1", dependencies=[Depends(require_user)]
    )
if Path("frontend/dist/index.html").exists():
    app.mount("/", StaticFiles(directory="frontend/dist", html=True))
