import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.agent.gemini import GeminiProvider
from app.agent.provider import Provider
from app.api.deps import SessionDep
from app.api.routes import router
from app.body_limit import BodyLimit
from app.config import get_settings
from app.db import get_engine
from app.errors import DomainError, ErrorCode
from app.logs import RequestLog, configure_logging
from app.mcp_server.server import build_mcp_app, build_mcp_server
from app.services.chat import ChatService
from app.services.order_status import CatchUpMiddleware, OrderStatusService

log = logging.getLogger(__name__)


async def on_domain_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, DomainError)  # noqa: S101  (registered for this type only)
    headers = {"WWW-Authenticate": "Bearer"} if exc.http_status == 401 else None
    return JSONResponse(exc.body(), status_code=exc.http_status, headers=headers)


async def on_validation_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)  # noqa: S101  (registered for this type only)
    # The rejected input is left out, because it can contain a password.
    problems = [
        {"field": ".".join(str(part) for part in e["loc"][1:]), "problem": e["msg"]}
        for e in exc.errors()
    ]
    error = DomainError(ErrorCode.VALIDATION, "The request is not valid.", problems=problems)
    return JSONResponse(error.body(), status_code=error.http_status)


async def on_unexpected_error(_: Request, exc: Exception) -> JSONResponse:
    log.error("unhandled error", exc_info=exc)
    body = {"error": {"code": "INTERNAL", "message": "Something went wrong.", "details": {}}}
    return JSONResponse(body, status_code=500)


def healthz() -> dict[str, str]:
    return {"status": "ok"}


def readyz(session: SessionDep) -> dict[str, str]:
    session.execute(text("SELECT 1"))
    return {"status": "ok"}


def configured_provider() -> Provider | None:
    settings = get_settings()
    if not settings.gemini_api_key:  # unset or empty
        return None
    return GeminiProvider(
        settings.gemini_api_key.get_secret_value(),
        settings.gemini_model,
        fallback_models=[
            m.strip() for m in settings.gemini_fallback_models.split(",") if m.strip()
        ],
    )


def create_app(provider: Provider | None = None) -> FastAPI:
    # Built per application: an MCP session manager can be started only once.
    mcp_server = build_mcp_server()
    mcp_app = build_mcp_app(mcp_server)
    chat = ChatService(provider or configured_provider())

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        settings = get_settings()
        configure_logging(settings.log_level)
        always_on = settings.order_status_enabled and not settings.order_status_on_request
        service = OrderStatusService() if always_on else None
        if service:
            service.start()
        # A mounted application's own lifespan does not run, so it is started here.
        async with mcp_server.session_manager.run():
            yield
            await chat.close()  # turns in progress still need the MCP server
        if service:
            service.stop()
        get_engine().dispose()

    app = FastAPI(title="Twiggy Genie", version="0.4.0", lifespan=lifespan)
    app.state.chat = chat
    if get_settings().order_status_on_request:
        app.add_middleware(CatchUpMiddleware)
    app.add_middleware(BodyLimit)
    app.add_middleware(RequestLog)  # added last, so it is outermost and sees every reply
    app.add_exception_handler(DomainError, on_domain_error)
    app.add_exception_handler(RequestValidationError, on_validation_error)
    app.add_exception_handler(Exception, on_unexpected_error)
    app.include_router(router)
    app.get("/healthz", tags=["health"])(healthz)
    app.get("/readyz", tags=["health"])(readyz)
    app.mount("/", mcp_app, name="mcp")  # last, because it answers whatever is left; serves /mcp
    return app


app = create_app()
