# MCP contract

**Designed in Phase 1. Implemented and tested with real clients in Phase 3.** Nothing here responds yet.

- Endpoint: `/mcp`, Streamable HTTP, official Python SDK 2.x.
- Authentication: `Authorization: Bearer <token>`. A missing, unknown, expired or revoked token gets `401`.
- The token decides the user. No tool takes a user id.
- Every tool has typed input and output schemas. Rule failures come back as tool errors with the codes in API_DOCUMENTATION.md.
- Restaurant descriptions are never returned, because some contain instructions aimed at assistants.

| Tool | Input | Output |
| --- | --- | --- |
| `search_restaurants` | all optional: `query`, `city`, `cuisine`, `restaurant_id`, `diet`, `exclude_allergens`, `max_price`, `min_rating`, `max_eta_minutes`, `min_spice`, `max_spice`, `open_only` (default true), `limit` | Restaurants with ETA, open state and matching dishes |
| `get_menu` | `restaurant_id` | Dishes with price, diet, Jain, spice, allergens, preparation time, availability, and whether each suits this user |
| `add_to_cart` | `dish_id`, `quantity` (default 1) | Updated cart |
| `view_cart` | none | Restaurant, items, subtotal, charges, total, warnings |
| `preview_order` | optional: `address_id`, `max_total` | Cart, total, address, ETA, dietary information, `confirmation_id`, `expires_at` |
| `place_order` | `confirmation_id` | Order, or a second confirmation id above ₹2,000 |
| `track_order` | `order_id` | Status, history with times, ETA |
| `cancel_order` | `order_id` | Cancelled order |

Search always applies the profile's diet and allergens. Filters can narrow that and never widen it.

The brief names exactly eight tools but also needs quantity changes and removals in chat. `add_to_cart` will therefore take a `mode`: `add` (default) or `set`, where `set` with quantity 0 removes the item. A plain `add_to_cart(dish_id, quantity)` call behaves as the official tests expect.

Connection steps for Claude Desktop, Cursor and MCP Inspector will be added once each has been tested.
