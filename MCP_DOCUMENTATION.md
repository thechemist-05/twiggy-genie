# MCP server

- **Endpoint:** `/mcp`, Streamable HTTP, official Python SDK 2.x. One endpoint serves the 2025 handshake protocol and the 2026-07-28 revision. No session is kept on the server.
- **Authentication:** `Authorization: Bearer <token>` on every request. A missing, unknown, expired or revoked token gets `401`.
- **Identity:** the token decides the user. No tool takes a user id.
- **Rules:** the tools call the same service functions as the REST API and add none of their own.

## Get a token

```bash
curl -s https://YOUR-HOST/api/eval/token -H 'content-type: application/json' \
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Bengaluru","budget":500}'
```

Each call creates a new user. The token lasts 72 hours. A token from `/api/auth/login` works as well.

## Connect a client

For a local server, `YOUR-HOST` is `http://localhost:8000`.

**MCP Inspector**

```bash
npx @modelcontextprotocol/inspector --cli https://YOUR-HOST/mcp --transport http \
  --header "Authorization: Bearer TOKEN" --method tools/list
```

Leave out `--cli` and everything after it for the browser version, then enter the URL and header there.

**Claude Code**

```bash
claude mcp add --transport http twiggy https://YOUR-HOST/mcp --header "Authorization: Bearer TOKEN"
```

**Cursor**, in `.cursor/mcp.json`

```json
{"mcpServers": {"twiggy": {"url": "https://YOUR-HOST/mcp", "headers": {"Authorization": "Bearer TOKEN"}}}}
```

**Claude Desktop**, in `claude_desktop_config.json`, through the `mcp-remote` bridge. It needs Node.js. For a local `http://` server, add `"--allow-http"` to `args`.

```json
{
  "mcpServers": {
    "twiggy": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "https://YOUR-HOST/mcp", "--header", "Authorization:${AUTH_HEADER}"],
      "env": {"AUTH_HEADER": "Bearer TOKEN"}
    }
  }
}
```

### What has been tested

| Client | Result |
| --- | --- |
| Official Python SDK client, both protocol versions | 34 automated tests in `tests/test_mcp.py`, against a real HTTP server |
| MCP Inspector 2.20.0 (command line) | All eight tools called; an order placed, tracked and cancelled |
| Claude Code 2.1.354 | Connected with a bearer header. No AI-driven order was run |
| `mcp-remote` 0.19.0, the bridge Claude Desktop uses | Listed the tools and changed a cart |
| Claude Desktop and Cursor themselves | **Not tested**. Neither app is available in the build environment |

## Tools

`tools/list` returns the full input and output schemas.

| Tool | Input | Output |
| --- | --- | --- |
| `search_restaurants` | all optional: `query`, `city`, `cuisine`, `restaurant_id`, `diet`, `exclude_allergens`, `min_price`, `max_price`, `min_rating`, `max_eta_minutes`, `min_spice`, `max_spice`, `open_only` (default true), `sort`, `limit` | `city`, `total_restaurants`, `matched_on`, `restaurants` with matching `dishes`, `notes` |
| `get_menu` | `restaurant_id` | `restaurant`, `dishes`, each with `suitable_for_you` and `conflicts` |
| `add_to_cart` | `dish_id`, `quantity` (default 1), `mode`: `add` (default) or `set` | The cart |
| `view_cart` | none | `restaurant`, `items`, `subtotal`, `charges`, `total`, `eta_minutes`, `warnings` |
| `preview_order` | optional: `address_id`, `max_total`, `deliver_at` | The cart's contents plus `deliver_at`, `delivery_address`, `diet`, `allergens_avoided`, `needs_second_confirmation`, `confirmation_id`, `expires_at` |
| `place_order` | `confirmation_id` | `status`, `message`, `order`, and a new `confirmation_id` when one is needed |
| `track_order` | `order_id` | The order with `status`, `history`, `estimated_delivery_at`, `is_preorder`, `scheduled_for`, `can_cancel` |
| `cancel_order` | `order_id` | The cancelled order |

- Search always applies the profile's diet and allergens. Filters narrow that and never widen it.
- `mode: "set"` gives a dish an exact quantity, whether or not it is in the cart yet, and 0 removes it. The brief fixes the number of tools at eight, so quantity changes live here.
- `place_order` returns `status: "confirmation_required"` above ₹2,000. Nothing has been ordered at that point. Ask the user again, then call it with the new `confirmation_id`.
- A restaurant outside its hours takes pre-orders. `deliver_at` on `preview_order` is a time such as `2026-12-23T19:30`, in India unless it has a zone. A refused time comes with the nearest free ones. The time and dishes of a placed pre-order are changed in the web app or the REST API, to keep the eight tools of the brief.
- Restaurant descriptions are never returned, because some contain instructions aimed at assistants.
- The dataset has no dish descriptions, so `get_menu` has none to return.

## Errors

A broken rule gives a result with `isError: true` and this JSON as its text:

```json
{"error": {"code": "ALLERGEN_CONFLICT", "message": "Lemon Rice (Regular) contains peanut.", "details": {"dish_id": "D0010", "allergens": ["peanut"]}}}
```

| Tool | Codes |
| --- | --- |
| `get_menu`, `track_order` | `NOT_FOUND` |
| `add_to_cart` | `NOT_FOUND`, `ALLERGEN_CONFLICT`, `ALLERGEN_UNVERIFIABLE`, `DIET_CONFLICT`, `DISH_UNAVAILABLE`, `RESTAURANT_CLOSED`, `OUT_OF_DELIVERY_AREA`, `DIFFERENT_RESTAURANT`, `VALIDATION` |
| `preview_order` | the rule codes above, `CART_EMPTY`, `ADDRESS_REQUIRED`, `BUDGET_EXCEEDED`, `SLOT_UNAVAILABLE`, `ORDER_LOCKED` |
| `place_order` | the preview codes, `CONFIRMATION_INVALID`, `CONFIRMATION_EXPIRED`, `CONFIRMATION_USED`, `CART_CHANGED` |
| `cancel_order` | `NOT_FOUND`, `INVALID_TRANSITION` |

Arguments that do not fit the schema also give `isError: true`, with a plain-text explanation.
