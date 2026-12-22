# Architecture

Sections marked *(Phase N)* are designed but not built.

## System

```mermaid
flowchart LR
  Web[Genie web app<br/>Next.js] -->|REST, SSE| API
  Ext[Claude Desktop, Cursor,<br/>MCP Inspector] -->|Streamable HTTP + bearer| MCP
  subgraph Backend[One FastAPI process]
    API[REST routes]
    Agent[Genie agent] -->|MCP client, user's own token| MCP["/mcp, 8 tools"]
    API --> Agent
    API --> SVC
    MCP --> SVC[Commerce services<br/>all rules live here]
    SVC --> REPO[Repositories]
    Worker[Order-status service] --> SVC
  end
  REPO --> DB[(PostgreSQL)]
  Agent -->|provider interface| LLM[LLM]
```

REST routes and MCP tools are thin adapters over the same service functions. Genie reaches commerce only as an MCP client over `/mcp`, carrying the signed-in user's token, so it has no more power than an external client.

## Stack

| Part | Choice | Reason |
| --- | --- | --- |
| API | Python 3.13, FastAPI, Pydantic 2 | One set of typed models yields validation, OpenAPI and MCP schemas |
| Data | PostgreSQL 16, SQLAlchemy 2.1, Alembic, psycopg 3 | Row locks, partial unique indexes and composite foreign keys carry several safety rules |
| MCP | Official `mcp` SDK, 2.x | One endpoint answers both 2025-era clients and the 2026-07-28 protocol revision |
| Agent | Own tool loop behind a small provider interface | The order gate must be code we control and test, and a framework would hide it |
| Web | Next.js, TypeScript, Tailwind | Server-side session cookie and streaming UI |
| Live updates | Server-Sent Events | Traffic is one way, so WebSockets add nothing |

There is no Redis, queue or vector store. PostgreSQL covers status polling and preference memory at this size.

## Data model

```mermaid
erDiagram
  users ||--|| user_profiles : has
  users ||--o{ user_allergens : declares
  users ||--o{ addresses : has
  users ||--o{ auth_tokens : holds
  users ||--o{ carts : owns
  users ||--o{ orders : places
  users ||--o{ conversations : has
  users ||--o{ user_preferences : has
  restaurants ||--o{ dishes : serves
  dishes ||--o{ dish_allergens : contains
  allergens ||--o{ dish_allergens : labels
  restaurants |o--o{ carts : "one per cart"
  carts ||--o{ cart_items : holds
  dishes ||--o{ cart_items : "added as"
  carts ||--o{ order_confirmations : "previewed as"
  addresses ||--o{ order_confirmations : "delivers to"
  order_confirmations ||--o| orders : "consumed by"
  orders ||--|{ order_items : contains
  orders ||--|{ order_status_events : logs
  conversations ||--o{ messages : contains
```

`import_runs` stands alone and keeps the report of each import.

Rules that the database enforces by itself, each covered by a test in `tests/test_schema_guarantees.py`:

| Rule | Mechanism |
| --- | --- |
| No order without a confirmation | `orders.confirmation_id` is NOT NULL and a foreign key |
| No replayed confirmation | `orders.confirmation_id` is UNIQUE |
| No use of another user's confirmation, cart or address | Composite foreign keys that include `user_id` |
| One restaurant per cart | Composite foreign keys that include `restaurant_id` |
| One active cart per user | Partial unique index |
| Each order status is recorded once | UNIQUE (`order_id`, `status`) |

Dataset ids are the primary keys, because the official tests use them. Prices are whole rupees, as supplied. Orders copy dish names, prices and the address, so later changes do not rewrite history.

## Domain rules

**Diet.** Veg accepts `veg`. Eggetarian accepts `veg` and `egg`. Non-veg accepts everything. Jain accepts only dishes with `jain_friendly` true.

**Allergens.** The menu labels seven: dairy, egg, gluten, peanut, shellfish, soy, tree nut. A dish is allowed only if its allergens are known and none match. If a user declares anything else, such as sesame, the data cannot show that any dish is safe, so the backend refuses and says why. Fish is the one exception. It has no label, but a dish classed veg or egg contains none, so only non-veg dishes are refused. Spellings are normalised on input, and broad words are widened: "nuts" means peanut and tree nut.

**Delivery ETA**. `prep + ceil(haversine_km × 1.3 ÷ 25 km/h × 60)`, using the longest preparation time in the cart. 1.3 converts straight-line to road distance and 25 km/h is a city average; both are our assumptions. From the city centres this gives 15 to 68 minutes across the dataset, with 603 dishes at or under 30.

**Address for evaluation users.** The token request has a city but no address, so the user gets a default address at that city's centre. Every restaurant is within 12.2 km of its city centre.

**Availability.** A restaurant takes orders only when `is_open` is true and the time in India is within `open_hours`. Hours such as 18:00-02:00 run past midnight. The project owner chose to enforce hours. `ENFORCE_OPEN_HOURS=false` leaves only `is_open`. One function, `services.catalog.closed`, decides for search, menu, cart, preview and placement.

**Delivery area.** 20 km. The farthest restaurant in the dataset is 12.2 km from its city centre.

**Charges**. The dataset has no fees, so none are invented. Charge lines are configurable and default to zero.

**Budget**. A limit stated in a request filters search results. `max_total` on a preview is a hard cap for that order and is checked again at placement. A profile's default budget does not block, but the cart and preview report the excess. Sample intent 5 needs this: it has a ₹400 budget and expects an above-₹2,000 confirmation, not a refusal.

**Above ₹2,000**. The first `place_order` returns a second confirmation id instead of an order. Only the second id places it.

**Order lifecycle**. PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED. Steps fall due 1 minute, 2 minutes, the preparation time and the quoted ETA after placement. A background thread claims due orders with `FOR UPDATE SKIP LOCKED`. Cancellation is allowed from PLACED and ACCEPTED only.

## Placing an order *(services built; Genie and MCP in Phases 3 and 4)*

```mermaid
sequenceDiagram
  actor U as User
  participant G as Genie
  participant M as /mcp
  participant S as Services
  U->>G: Order something spicy under ₹300
  G->>M: search_restaurants, add_to_cart, preview_order
  M->>S: validate diet, allergens, availability
  S-->>G: preview + confirmation id
  G-->>U: Cart, total, ETA. Shall I place it?
  U->>G: Yes, place it
  G->>M: place_order(confirmation id)
  M->>S: lock, re-run every check, consume id, create order
  S-->>U: Order placed
```

## Agent *(Phase 4)*

- A turn loads the saved constraints and recent messages, then runs a bounded tool loop.
- Constraints are stored as structured state (`conversations.state`), so they survive long chats and language switches.
- `place_order` is not offered to the model unless the latest user message approves the latest preview. The gate is code. The model never holds the confirmation id.
- The provider interface has one method: messages and tool schemas in, text and tool calls out as a stream. Token counts come back with it for cost reporting.

## Risks

| Risk | Handling |
| --- | --- |
| Some sample intents cannot be met literally by the data | Listed in EVALUATION.md. The agent must say so and offer an alternative |
| Evaluators testing between 02:00 and 10:00 India time, when everything is closed | Documented in the README, and errors state the opening hours. `ENFORCE_OPEN_HOURS=false` removes the risk |
| Model variance in agent scores | Safety is enforced outside the model, and evaluation reports pass rates over repeated runs |
| Two `place_order` calls at once | Row lock plus the unique key |
| Hosting that sleeps when idle stalls status progression | Transitions are due times in the database, so a late worker catches up |
