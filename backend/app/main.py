import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.deps import SessionDep
from app.api.routes import router
from app.config import get_settings
from app.db import get_engine
from app.errors import DomainError, ErrorCode
from app.logs import RequestLog, configure_logging
from app.services.order_status import OrderStatusService

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings.log_level)
    service = OrderStatusService() if settings.order_status_enabled else None
    if service:
        service.start()
    yield
    if service:
        service.stop()
    get_engine().dispose()


app = FastAPI(title="Twiggy Genie", version="0.2.0", lifespan=lifespan)
app.add_middleware(RequestLog)
app.include_router(router)


@app.exception_handler(DomainError)
async def on_domain_error(_: Request, exc: DomainError) -> JSONResponse:
    headers = {"WWW-Authenticate": "Bearer"} if exc.http_status == 401 else None
    return JSONResponse(exc.body(), status_code=exc.http_status, headers=headers)


@app.exception_handler(RequestValidationError)
async def on_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    # The rejected input is left out, because it can contain a password.
    problems = [
        {"field": ".".join(str(part) for part in e["loc"][1:]), "problem": e["msg"]}
        for e in exc.errors()
    ]
    error = DomainError(ErrorCode.VALIDATION, "The request is not valid.", problems=problems)
    return JSONResponse(error.body(), status_code=error.http_status)


@app.exception_handler(Exception)
async def on_unexpected_error(_: Request, exc: Exception) -> JSONResponse:
    log.error("unhandled error", exc_info=exc)
    body = {"error": {"code": "INTERNAL", "message": "Something went wrong.", "details": {}}}
    return JSONResponse(body, status_code=500)


@app.get("/healthz", tags=["health"])
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/readyz", tags=["health"])
def readyz(session: SessionDep) -> dict[str, str]:
    session.execute(text("SELECT 1"))
    return {"status": "ok"}
