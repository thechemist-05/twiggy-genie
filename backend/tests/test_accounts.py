from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from tests.conftest import Clock
from tests.helpers import Api

NewUser = Callable[..., Api]
ACCOUNT = {
    "password": "correct horse battery", "name": "Asha", "city": "Pune", "diet": "jain",
    "allergens": ["Peanuts"], "default_budget": 400,
}  # fmt: skip


def register(client: TestClient, email: str, **fields: Any) -> Api:
    response = client.post("/api/auth/register", json={**ACCOUNT, "email": email, **fields})
    assert response.status_code == 201, response.text
    return Api(client, response.json()["token"])


# --- Evaluation token contract ---


def test_exact_contract_from_the_brief(client: TestClient) -> None:
    body = {"diet": "veg", "allergens": ["peanuts"], "city": "Bengaluru", "budget": 500}
    response = client.post("/api/eval/token", json=body)
    assert response.status_code == 200
    assert list(response.json()) == ["token"]
    me = Api(client, response.json()["token"]).ok("GET", "/me")
    assert (me["diet"], me["allergens"], me["city"]) == ("veg", ["peanut"], "Bengaluru")
    assert me["default_budget"] == 500
    assert me["addresses"][0]["is_default"]


@pytest.mark.parametrize("diet", ["veg", "jain", "eggetarian", "nonveg"])
def test_every_diet_value_works(new_user: NewUser, diet: str) -> None:
    assert new_user(diet).ok("GET", "/me")["diet"] == diet


def test_same_request_twice_makes_two_separate_users(new_user: NewUser) -> None:
    first, second = new_user(), new_user()
    assert first.token != second.token
    first.add("D0001")
    assert second.ok("GET", "/cart")["items"] == []


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"diet": "vegan", "city": "Pune"},
        {"diet": "veg"},
        {"diet": "veg", "city": "Atlantis"},
        {"diet": "veg", "city": "Pune", "budget": 0},
        {"diet": "veg", "city": "Pune", "budget": "500"},
        {"diet": "veg", "city": "Pune", "allergens": "peanuts"},
        {"diet": "veg", "city": "Pune", "allergens": [""]},
        [],
    ],
)
def test_malformed_requests_create_nothing(
    client: TestClient, engine: Engine, body: object
) -> None:
    with engine.connect() as conn:
        before = conn.scalar(text("SELECT count(*) FROM users"))
        response = client.post("/api/eval/token", json=body)
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "VALIDATION"
        assert conn.scalar(text("SELECT count(*) FROM users")) == before


def test_broken_json_is_a_validation_error(client: TestClient) -> None:
    response = client.post("/api/eval/token", content="{", headers={"content-type": "text/json"})
    assert response.status_code == 422


def test_token_endpoint_is_rate_limited(client: TestClient) -> None:
    body = {"diet": "veg", "city": "Pune"}
    codes = {client.post("/api/eval/token", json=body).status_code for _ in range(121)}
    assert codes == {200, 429}


# --- Registration, login, logout ---


def test_register_login_logout(client: TestClient) -> None:
    user = register(client, "Asha@Example.com")
    me = user.ok("GET", "/me")
    assert (me["email"], me["name"], me["diet"]) == ("asha@example.com", "Asha", "jain")

    wrong = {"email": "asha@example.com", "password": "not the password"}
    assert client.post("/api/auth/login", json=wrong).status_code == 401
    right = {"email": "ASHA@example.com", "password": ACCOUNT["password"]}
    again = Api(client, client.post("/api/auth/login", json=right).json()["token"])
    assert again.ok("GET", "/me") == me

    user.ok("POST", "/auth/logout")
    user.refused("UNAUTHENTICATED", "GET", "/me")
    again.ok("GET", "/me")  # the other session is unaffected


def test_duplicate_email_is_refused(client: TestClient) -> None:
    register(client, "twice@example.com")
    body = {**ACCOUNT, "email": "TWICE@example.com"}
    response = client.post("/api/auth/register", json=body)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "EMAIL_TAKEN"


def test_unknown_and_wrong_login_look_the_same(client: TestClient) -> None:
    register(client, "known@example.com")
    replies = [
        client.post("/api/auth/login", json={"email": email, "password": "wrong password"})
        for email in ("known@example.com", "unknown@example.com")
    ]
    assert replies[0].status_code == replies[1].status_code == 401
    assert replies[0].json() == replies[1].json()


def test_password_guessing_is_limited(client: TestClient) -> None:
    body = {"email": "target@example.com", "password": "guess"}
    codes = [client.post("/api/auth/login", json=body).status_code for _ in range(11)]
    assert codes == [401] * 10 + [429]


def test_secrets_are_not_stored_or_echoed(client: TestClient, engine: Engine) -> None:
    user = register(client, "secret@example.com")
    with engine.connect() as conn:
        dump = str(conn.execute(text("SELECT * FROM users")).all())
        dump += str(conn.execute(text("SELECT * FROM auth_tokens")).all())
    assert user.token not in dump
    assert ACCOUNT["password"] not in dump
    assert "$argon2id$" in dump
    short = client.post(
        "/api/auth/register", json={**ACCOUNT, "email": "x@y.com", "password": "hunter2"}
    )
    assert short.status_code == 422
    assert "hunter2" not in short.text


# --- Tokens ---


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/me"), ("PATCH", "/me"), ("GET", "/restaurants"),
        ("GET", "/restaurants/R001/menu"),
        ("GET", "/dishes/D0001"), ("GET", "/cart"), ("POST", "/cart/items"), ("DELETE", "/cart"),
        ("POST", "/orders/preview"), ("POST", "/orders"), ("GET", "/orders"),
        ("POST", "/auth/logout"),
    ],
)  # fmt: skip
def test_routes_need_a_valid_token(client: TestClient, method: str, path: str) -> None:
    for headers in ({}, {"Authorization": "Bearer nonsense"}, {"Authorization": "Basic abc"}):
        response = client.request(method, f"/api{path}", headers=headers)
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"


def test_expired_token_is_refused(new_user: NewUser, clock: Clock) -> None:
    user = new_user()
    clock.now += timedelta(hours=72)
    user.refused("UNAUTHENTICATED", "GET", "/me")


# --- Profile and addresses ---


def test_profile_update_changes_only_what_is_sent(new_user: NewUser) -> None:
    user = new_user("veg", allergens=["soy"], budget=300)
    me = user.ok("PATCH", "/me", json={"allergens": ["milk"], "name": "Ravi"})
    assert (me["allergens"], me["name"], me["diet"]) == (["dairy"], "Ravi", "veg")
    assert me["default_budget"] == 300
    assert user.ok("PATCH", "/me", json={"default_budget": None})["default_budget"] is None
    user.refused("VALIDATION", "PATCH", "/me", json={"diet": None})
    user.refused("VALIDATION", "PATCH", "/me", json={"user_id": "someone-else"})


def test_unlabelled_allergens_are_shown_to_the_user(new_user: NewUser) -> None:
    me = new_user(allergens=["sesame", "soy"]).ok("GET", "/me")
    assert me["unverifiable_allergens"] == ["sesame"]


def test_addresses(new_user: NewUser) -> None:
    user, other = new_user(), new_user()
    home = {"line1": "12 MG Road", "city": "Bengaluru", "lat": 12.975, "lng": 77.606}
    added = user.ok("POST", "/me/addresses", json={**home, "is_default": True})
    listed = user.ok("GET", "/me")["addresses"]
    assert [a["is_default"] for a in listed] == [True, False]
    assert listed[0]["id"] == added["id"]
    assert not added["location_approximate"]
    user.refused("VALIDATION", "POST", "/me/addresses", json={**home, "lng": None})

    path = f"/me/addresses/{added['id']}"
    other.refused("NOT_FOUND", "DELETE", path)
    other.refused("NOT_FOUND", "POST", f"{path}/default")
    user.ok("POST", f"/me/addresses/{listed[1]['id']}/default")
    user.ok("DELETE", path)
    assert [a["id"] for a in user.ok("GET", "/me")["addresses"]] == [listed[1]["id"]]
