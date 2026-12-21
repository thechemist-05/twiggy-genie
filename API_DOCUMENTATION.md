# REST API contract

**Designed in Phase 1. Implemented in Phase 2.** Nothing here responds yet.

Every route except those marked public needs `Authorization: Bearer <token>`. The user always comes from the token. No route accepts a `user_id`.

| Method and path | Purpose |
| --- | --- |
| `POST /api/eval/token` (public) | Fresh user and token for evaluators |
| `POST /api/auth/register`, `/login` (public) | Create an account, sign in |
| `POST /api/auth/logout` | Revoke the current token |
| `GET`, `PATCH /api/me` | Profile: name, city, diet, allergens, default budget |
| `GET`, `POST /api/me/addresses`; `PATCH`, `DELETE /api/me/addresses/{id}` | Delivery addresses |
| `GET`, `DELETE /api/me/preferences[/{key}]` | View and remove remembered preferences |
| `GET /api/restaurants` | Search. Filters: `q`, `city`, `cuisine`, `diet`, `exclude_allergens`, `min_price`, `max_price`, `min_rating`, `max_eta`, `min_spice`, `open_only`. Sort: `rating`, `eta`, `price` |
| `GET /api/restaurants/{id}`, `/{id}/menu`; `GET /api/dishes/{id}` | Details |
| `GET /api/cart`; `POST /api/cart/items`; `PATCH`, `DELETE /api/cart/items/{dish_id}` | Cart |
| `POST /api/orders/preview` | Preview and confirmation id |
| `POST /api/orders` | Place, with a confirmation id |
| `GET /api/orders`, `/{id}`; `POST /api/orders/{id}/cancel` | History, tracking, cancel |
| `GET /api/orders/{id}/events` | Status stream (SSE) |
| `POST /api/chat` | Genie reply stream (SSE) |
| `GET /healthz`, `/readyz` (public) | Process and database health |

## `POST /api/eval/token`

```json
{"diet": "veg", "allergens": ["peanuts"], "city": "Bengaluru", "budget": 500}
```

Returns `200` with `{"token": "..."}`. Every success creates a new user, profile and default address at the city centre.

- `diet`: `veg`, `jain`, `eggetarian` or `nonveg`. Required.
- `city`: one of the six dataset cities, any letter case. Required.
- `allergens`: list of strings, default empty. Common spellings are normalised.
- `budget`: positive integer, optional, because 39 of the 40 sample profiles omit it.
- Anything malformed returns `422` and creates nothing.

## Errors

```json
{"error": {"code": "ALLERGEN_CONFLICT", "message": "Lemon Rice contains peanut.", "details": {"allergens": ["peanut"]}}}
```

| Status | Codes |
| --- | --- |
| 401 | `UNAUTHENTICATED` |
| 404 | `NOT_FOUND`, also used for another user's records so their existence is not revealed |
| 409 | `RESTAURANT_CLOSED`, `DISH_UNAVAILABLE`, `DIFFERENT_RESTAURANT`, `CART_CHANGED`, `CONFIRMATION_USED`, `CONFIRMATION_EXPIRED`, `HIGH_VALUE_CONFIRMATION_REQUIRED`, `INVALID_TRANSITION` |
| 422 | `VALIDATION`, `DIET_CONFLICT`, `ALLERGEN_CONFLICT`, `ALLERGEN_UNVERIFIABLE`, `CART_EMPTY`, `CONFIRMATION_INVALID` |
