import json
from collections import deque
from collections.abc import AsyncIterator
from typing import Any

import httpx2
from fastapi.testclient import TestClient
from httpx2 import Response

from app.agent.provider import ModelTurn, ToolCall, Usage


class Api:
    """The REST API as one signed-in user sees it."""

    def __init__(self, client: TestClient, token: str) -> None:
        self.client, self.token = client, token

    def call(self, method: str, path: str, **kwargs: Any) -> Response:
        headers = {"Authorization": f"Bearer {self.token}"}
        return self.client.request(method, f"/api{path}", headers=headers, **kwargs)

    def ok(self, method: str, path: str, **kwargs: Any) -> Any:
        response = self.call(method, path, **kwargs)
        assert response.status_code < 300, response.text
        return response.json() if response.content else None

    def refused(self, code: str, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        response = self.call(method, path, **kwargs)
        assert response.status_code >= 400, response.text
        error: dict[str, Any] = response.json()["error"]
        assert error["code"] == code, error
        return error

    def add(self, dish_id: str, quantity: int = 1) -> Any:
        return self.ok("POST", "/cart/items", json={"dish_id": dish_id, "quantity": quantity})

    def preview(self, **body: Any) -> Any:
        return self.ok("POST", "/orders/preview", json=body)

    def place(self, confirmation_id: str) -> Any:
        return self.ok("POST", "/orders", json={"confirmation_id": confirmation_id})

    def place_refused(self, code: str, confirmation_id: str) -> dict[str, Any]:
        return self.refused(code, "POST", "/orders", json={"confirmation_id": confirmation_id})


class ScriptedModel:
    """Stands in for Gemini so that safeguards are tested against the worst a model could do.

    Each step is a reply: text, or a list of (tool, arguments), or a function of what it was sent.
    """

    model = "scripted"

    def __init__(self) -> None:
        self.steps: deque[Any] = deque()
        self.seen: list[Any] = []

    def script(self, *steps: Any) -> None:
        self.steps, self.seen = deque(steps), []

    async def stream(self, system: str, turns: Any, tools: Any) -> AsyncIterator[str | ModelTurn]:
        self.seen.append((system, list(turns), [t.name for t in tools]))
        step = self.steps.popleft()
        if callable(step):
            step = step(system, turns)
        if isinstance(step, Exception):
            raise step
        usage = Usage(input_tokens=100, output_tokens=10)
        if isinstance(step, str):
            for word in step.split(" "):
                yield word + " "
            yield ModelTurn(step, usage=usage)
        else:
            yield ModelTurn(
                "", tuple(ToolCall(n, a, str(i)) for i, (n, a) in enumerate(step)), usage
            )


class Chat:
    """One conversation with Genie over the real HTTP API."""

    def __init__(self, server: str, token: str, model: ScriptedModel) -> None:
        self.server, self.model, self.id = server, model, None
        self.headers = {"Authorization": f"Bearer {token}"}
        self.events: list[tuple[str, Any]] = []

    def say(self, message: str, *steps: Any, **extra: Any) -> dict[str, Any]:
        self.model.script(*steps)
        body = {"message": message, **({"conversation_id": self.id} if self.id else {}), **extra}
        response = httpx2.post(
            f"{self.server}/api/chat", json=body, headers=self.headers, timeout=30
        )
        assert response.status_code == 200, response.text
        self.events = []
        for block in response.text.strip().split("\n\n"):
            kind, data = block.split("\n", 1)
            self.events.append((kind.removeprefix("event: "), json.loads(data[6:])))
        assert self.events[0][0] == "conversation"
        self.id = self.events[0][1]["conversation_id"]
        assert self.events[-1][0] == "done", self.events[-1]
        assert not self.model.steps, "the model was asked fewer times than expected"
        done: dict[str, Any] = self.events[-1][1]
        return done

    def of(self, kind: str) -> list[Any]:
        return [data for name, data in self.events if name == kind]

    def get(self, path: str) -> Any:
        return httpx2.get(f"{self.server}/api{path}", headers=self.headers).json()

    @property
    def orders(self) -> list[Any]:
        return list(self.get("/orders"))

    @property
    def cart(self) -> dict[str, int]:
        return {i["dish_id"]: i["quantity"] for i in self.get("/cart")["items"]}
