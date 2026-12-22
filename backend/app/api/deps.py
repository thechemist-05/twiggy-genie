import secrets
import threading
import time
from collections import deque
from collections.abc import Callable, Iterator
from datetime import datetime
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app import clock
from app.config import get_settings
from app.db import transaction
from app.errors import DomainError, ErrorCode
from app.services.accounts import Principal, authenticate

_bearer = HTTPBearer(auto_error=False)


def get_session() -> Iterator[Session]:
    with transaction() as session:
        yield session


def get_now() -> datetime:
    return clock.utc_now()


# scope="function" commits before the response is sent, so a client never sees a success that a
# failed commit then undoes, and its next request always sees this one's changes.
SessionDep = Annotated[Session, Depends(get_session, scope="function")]
Now = Annotated[datetime, Depends(get_now)]


def get_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> str:
    return credentials.credentials if credentials else ""


BearerToken = Annotated[str, Depends(get_token)]


def get_principal(session: SessionDep, now: Now, token: BearerToken) -> Principal:
    return authenticate(session, token, now)


CurrentUser = Annotated[Principal, Depends(get_principal)]


class RateLimiter:
    """Sliding one-minute window per key, held in this process."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str, limit: int) -> None:
        now = time.monotonic()
        with self._lock:
            if len(self._hits) > 10_000:  # drop idle keys so memory stays bounded
                self._hits = {k: h for k, h in self._hits.items() if h and h[-1] > now - 60}
            hits = self._hits.setdefault(key, deque())
            while hits and hits[0] <= now - 60:
                hits.popleft()
            if len(hits) >= limit:
                raise DomainError(ErrorCode.RATE_LIMITED, "Too many requests. Wait a minute.")
            hits.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = RateLimiter()


def client_address(request: Request) -> str:
    """Who is calling. A caller can write any X-Forwarded-For, so only the entries added by our own
    proxies count: the last ones."""
    settings = get_settings()
    given = request.headers.get("x-proxy-secret", "")
    if settings.proxy_secret and secrets.compare_digest(
        given.encode(), settings.proxy_secret.get_secret_value().encode()
    ):
        return request.headers.get("x-client-address", "unknown")
    hops = [h.strip() for h in request.headers.get("x-forwarded-for", "").split(",") if h.strip()]
    if 0 < settings.trusted_proxies <= len(hops):
        return hops[-settings.trusted_proxies]
    return request.client.host if request.client else "unknown"


def rate_limit(name: str, limit: Callable[[], int]) -> Callable[[Request], None]:
    def dependency(request: Request) -> None:
        limiter.check(f"{name}:{client_address(request)}", limit())

    return dependency
