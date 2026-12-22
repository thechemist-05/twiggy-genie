# REST API

Built in Phase 2, except the rows marked with a later phase. A running server has the full schemas at `/docs` and `/openapi.json`.

Every route except those marked public needs `Authorization: Bearer <token>`. The user always comes from the token. No route accepts a `user_id`.

| Method and path | Purpose |
| --- | --- |
| `POST /api/eval/token` (public) | Fresh user and token for evaluators |
| `POST /api/auth/register`, `/login` (public) | Create an account, sign in |
| `POST /api/auth/logout` | Revoke the current token |
| `GET`, `PATCH /api/me` | Profile: name, city, diet, allergens, default budget |
| `POST /api/me/addresses`; `POST /api/me/addresses/{id}/default`; `DELETE /api/me/addresses/{id}` | Delivery addresses, which `GET /api/me` lists. Without `lat` and `lng`, the city centre is used and marked approximate |
| `GET`, `DELETE /api/me/preferences[/{key}]` | View and remove remembered preferences *(Phase 7)* |
| `GET /api/restaurants` | Search. Filters: `query`, `city`, `cuisine`, `restaurant_id`, `diet`, `exclude_allergens` (repeatable), `min_price`, `max_price`, `min_rating`, `max_eta_minutes`, `min_spice`, `max_spice`, `open_only` (default true), `limit`, `dishes_per_restaurant`. `sort`: `relevance`, `rating`, `eta`, `price` |
| `GET /api/restaurants/{id}`, `/{id}/menu`; `GET /api/dishes/{id}` | Details |
| `GET /api/cart`; `POST /api/cart/items`; `PATCH`, `DELETE /api/cart/items/{dish_id}`; `DELETE /api/cart` | Cart |
| `POST /api/orders/preview` | Preview and confirmation id. Optional `address_id` and `max_total` |
| `POST /api/orders` | Place, with a `confirmation_id`. `201` with the order. Above ₹2,000 the first call gives `409 HIGH_VALUE_CONFIRMATION_REQUIRED` with a new id in `details` |
| `GET /api/orders`, `/{id}`; `POST /api/orders/{id}/cancel` | History, tracking, cancel |
| `GET /api/orders/{id}/events` | Status stream (SSE) |
| `POST /api/chat` | Genie reply stream (SSE) *(Phase 4)* |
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
- The token lasts 72 hours. The endpoint allows 120 requests a minute from one address.
- Restaurants keep India opening hours. See the README before testing overnight.

## Errors

```json
{"error": {"code": "ALLERGEN_CONFLICT", "message": "Lemon Rice contains peanut.", "details": {"allergens": ["peanut"]}}}
```

| Status | Codes |
| --- | --- |
| 401 | `UNAUTHENTICATED` |
| 404 | `NOT_FOUND`, also used for another user's records so their existence is not revealed |
| 409 | `EMAIL_TAKEN`, `RESTAURANT_CLOSED`, `DISH_UNAVAILABLE`, `DIFFERENT_RESTAURANT`, `CART_CHANGED`, `CONFIRMATION_USED`, `CONFIRMATION_EXPIRED`, `HIGH_VALUE_CONFIRMATION_REQUIRED`, `INVALID_TRANSITION` |
| 422 | `VALIDATION`, `DIET_CONFLICT`, `ALLERGEN_CONFLICT`, `ALLERGEN_UNVERIFIABLE`, `OUT_OF_DELIVERY_AREA`, `ADDRESS_REQUIRED`, `BUDGET_EXCEEDED`, `CART_EMPTY`, `CONFIRMATION_INVALID` |
| 429 | `RATE_LIMITED` |
