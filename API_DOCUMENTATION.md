# REST API

A running server has the full schemas at `/docs` and `/openapi.json`.

Every route except those marked public needs `Authorization: Bearer <token>`. The user always comes from the token. No route accepts a `user_id`.

| Method and path | Purpose |
| --- | --- |
| `POST /api/eval/token` (public) | Fresh user and token for evaluators |
| `POST /api/auth/register`, `/login` (public) | Create an account, sign in |
| `POST /api/auth/logout` | Revoke the current token |
| `GET`, `PATCH /api/me` | Profile: name, city, diet, allergens, default budget |
| `POST /api/me/addresses`; `POST /api/me/addresses/{id}/default`; `DELETE /api/me/addresses/{id}` | Delivery addresses, which `GET /api/me` lists. Without `lat` and `lng`, the city centre is used and marked approximate |
| `GET`, `PATCH /api/me/memory` | Usual orders, worked out from real orders. `{"enabled": false}` switches them off |
| `PUT`, `DELETE /api/me/memory/usuals/{restaurant_id}` | Change or forget one |
| `POST /api/me/memory/usuals/{restaurant_id}/cart` | Put one in the cart, with every cart rule applied |
| `GET /api/suggestions` | Up to six dishes for the time of day and the weather. `weather` is null when unknown |
| `GET /api/restaurants` | Search. Filters: `query`, `city`, `cuisine`, `restaurant_id`, `diet`, `exclude_allergens` (repeatable), `min_price`, `max_price`, `min_rating`, `max_eta_minutes`, `min_spice`, `max_spice`, `open_only` (default true), `limit`, `dishes_per_restaurant`. `sort`: `relevance`, `rating`, `eta`, `price` |
| `GET /api/restaurants/{id}`, `/{id}/menu`; `GET /api/dishes/{id}` | Details |
| `GET /api/cart`; `POST /api/cart/items`; `PATCH`, `DELETE /api/cart/items/{dish_id}`; `DELETE /api/cart` | Cart |
| `POST /api/orders/preview` | Preview and confirmation id. Optional `address_id` and `max_total` |
| `POST /api/orders` | Place, with a `confirmation_id`. `201` with the order. Above ₹2,000 the first call gives `409 HIGH_VALUE_CONFIRMATION_REQUIRED` with a new id in `details` |
| `GET /api/orders`, `/{id}`; `POST /api/orders/{id}/cancel` | History, tracking, cancel |
| `GET /api/orders/{id}/events` | Status stream (SSE) |
| `POST /api/chat` | Genie reply stream (SSE), described below |
| `GET /api/conversations`; `GET`, `DELETE /api/conversations/{id}` | Saved conversations. The list gives each one's opening message as `title` |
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

## `POST /api/chat`

Send `{"message": "...", "conversation_id": "..."}`. Leave out the id to start a conversation. The button under a preview also sends `approve_message_id`, the id of the reply that showed it.

| Event | Data |
| --- | --- |
| `conversation` | `conversation_id`, always first |
| `text` | `delta`, the next piece of the reply in Markdown |
| `tool` | `id`, `name`, `label`, `status` (`running`, `done`, `failed`) and a one-line `summary` |
| `cart` | The cart, after Genie changes it |
| `preview` | The order preview, without its confirmation id |
| `confirm_again` | `total`, for an order above ₹2,000 |
| `order` | The placed order |
| `done` | `message_id`, full `text`, `awaiting_approval`, `error`, and `usage` with models used, tokens, latency and estimated cost |
| `error` | The turn failed |

## Errors

```json
{"error": {"code": "ALLERGEN_CONFLICT", "message": "Lemon Rice contains peanut.", "details": {"allergens": ["peanut"]}}}
```

| Status | Codes |
| --- | --- |
| 401 | `UNAUTHENTICATED` |
| 404 | `NOT_FOUND`, also used for another user's records so their existence is not revealed |
| 409 | `EMAIL_TAKEN`, `RESTAURANT_CLOSED`, `DISH_UNAVAILABLE`, `DIFFERENT_RESTAURANT`, `CART_CHANGED`, `CONFIRMATION_USED`, `CONFIRMATION_EXPIRED`, `HIGH_VALUE_CONFIRMATION_REQUIRED`, `INVALID_TRANSITION`, `CONVERSATION_BUSY` |
| 413 | `TOO_LARGE`, for a body over 256 KB |
| 422 | `VALIDATION`, `DIET_CONFLICT`, `ALLERGEN_CONFLICT`, `ALLERGEN_UNVERIFIABLE`, `OUT_OF_DELIVERY_AREA`, `ADDRESS_REQUIRED`, `BUDGET_EXCEEDED`, `CART_EMPTY`, `CONFIRMATION_INVALID` |
| 429 | `RATE_LIMITED` |
| 503 | `AGENT_UNAVAILABLE` |
