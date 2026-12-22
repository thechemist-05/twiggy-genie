from typing import Any

from fastapi.testclient import TestClient
from httpx2 import Response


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
