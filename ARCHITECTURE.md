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
  orders |o--o{ carts : "changed in"
  restaurants ||--o| kitchen_keys : "opens queue with"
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
| A scheduled order has a delivery time and a hand-over time | CHECK constraint |
| Each order status is recorded once | UNIQUE (`order_id`, `status`) |

Dataset ids are the primary keys, because the official tests use them. Prices are whole rupees, as supplied. Orders copy dish names, prices and the address, so later changes do not rewrite history.

## Domain rules

**Diet.** Veg accepts `veg`. Eggetarian accepts `veg` and `egg`. Non-veg accepts everything. Jain accepts only dishes with `jain_friendly` true.

**Allergens.** The menu labels seven: dairy, egg, gluten, peanut, shellfish, soy, tree nut. A dish is allowed only if its allergens are known and none match. If a user declares anything else, such as sesame, the data cannot show that any dish is safe, so the backend refuses and says why. Fish is the one exception. It has no label, but a dish classed veg or egg contains none, so only non-veg dishes are refused. Spellings are normalised on input, and broad words are widened: "nuts" means peanut and tree nut.

**Delivery ETA**. `prep + ceil(haversine_km × 1.3 ÷ 25 km/h × 60)`, using the longest preparation time in the cart. 1.3 converts straight-line to road distance and 25 km/h is a city average; both are our assumptions. From the city centres this gives 15 to 68 minutes across the dataset, with 603 dishes at or under 30.

**Address for evaluation users.** The token request has a city but no address, so the user gets a default address at that city's centre. Every restaurant is within 12.2 km of its city centre.

**Availability.** A restaurant takes orders for now only when `is_open` is true and the time in India is within `open_hours`. Outside its hours it takes pre-orders. When `is_open` is false it takes neither. Hours such as 18:00-02:00 run past midnight. The project owner chose to enforce hours. `ENFORCE_OPEN_HOURS=false` leaves only `is_open`. One function, `services.catalog.closed`, decides for search, menu, cart, preview and placement.

**Delivery area.** 20 km. The farthest restaurant in the dataset is 12.2 km from its city centre.

**Charges**. The dataset has no fees, so none are invented. Charge lines are configurable and default to zero.

**Budget**. A limit stated in a request filters search results. `max_total` on a preview is a hard cap for that order and is checked again at placement. A profile's default budget does not block, but the cart and preview report the excess. Sample intent 5 needs this: it has a ₹400 budget and expects an above-₹2,000 confirmation, not a refusal.

**Above ₹2,000**. The first `place_order` returns a second confirmation id instead of an order. Only the second id places it.

**Order lifecycle**. PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED. Steps fall due 1 minute, 2 minutes, the preparation time and the quoted ETA after placement. A background thread claims due orders with `FOR UPDATE SKIP LOCKED`. On a host that stops the server between requests (`ORDER_STATUS_ON_REQUEST=true`), the same step runs before each request and whenever the host's scheduler calls `/api/internal/advance-orders`. Cancellation is allowed until cooking starts: from SCHEDULED, PLACED and ACCEPTED.

## Pre-orders

An order with a delivery time starts as SCHEDULED, then follows the same path from ACCEPTED on.

| Moment | What happens |
| --- | --- |
| Placed | Stored as SCHEDULED, with the time it is due to be handed over. The restaurant's active queue does not include it |
| Delivery time − ETA − 5 minutes | Checked again, then ACCEPTED: it joins the active queue. Its time and dishes can no longer change |
| Delivery time − ETA | PREPARING. It can no longer be cancelled |
| + preparation time | OUT_FOR_DELIVERY |
| Delivery time | DELIVERED |

- **Which times.** `domain/hours.py` lists them, every 15 minutes for seven days, in India time. The hand-over, cooking and travel must all fit after opening, and the food must arrive before closing. The same rule checks the time at preview, at placement and when an order moves. A restaurant takes ten pre-orders for one time. An advisory lock on that time stops two people taking the last place.
- **Handing over.** The order-status service does it. The due time is in the database, so a restart loses nothing. A row lock and the UNIQUE (`order_id`, `status`) rule make it happen once, however many servers run. Each order has its own savepoint, so one that fails does not hold up the rest.
- **If things changed.** At hand-over the hours, `is_open`, each dish and the customer's diet and allergies are checked again. If the order cannot be kept it is cancelled, and the reason is stored and shown. Until then the order page warns about it and the customer can move or change the order. The price stays as agreed.
- **After an outage.** An order handed over late is cooked and delivered that much later. Past 30 minutes it is cancelled with a reason.
- **Changing dishes.** They are copied to the cart, which remembers the order. A new preview and confirmation then update that order in place, so there is never a second one. If the restaurant received it meanwhile, the change is refused.
- **The restaurant's view.** `/api/kitchen/orders` lists active and scheduled orders separately, with cooking and delivery times. A key opens one restaurant's queue. Only its hash is stored. The view holds no customer name or address.

## Placing an order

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
  Note over G: code recognises the yes, no model involved
  G->>M: place_order(confirmation id)
  M->>S: lock, re-run every check, consume id, create order
  S-->>U: Order placed
```

## Agent

`app/agent/genie.py` runs one turn. It connects to `/mcp` over HTTP with the user's token, as any client does.

- **Two paths.** If the message approves the waiting preview, code calls `place_order` and writes the reply. The model is not consulted. Otherwise the model runs, for at most eight steps.
- **What the model can use.** Seven MCP tools and a local `remember_constraints`. `place_order` is never offered, and the confirmation id never appears in anything the model or the browser receives.
- **What counts as approval.** `approval.py` accepts a message only when every word is in a small English and Hinglish vocabulary and it says yes. A bare "yes" counts only as a direct answer to the preview. "Ok" does not count. The button under a preview approves only that preview.
- **Fixed text.** The preview, the second request above ₹2,000 and the order result are written by code, so they are always shown in full.
- **Constraints.** Kept as data in `conversations.state`. Code adds them to every search and preview, even when the model forgets. An allergy mentioned only in chat is also checked before a dish is added.
- **Facts.** Each step gets the real cart, the profile, the last three orders, usual orders, the time of day, the weather if known, and dishes seen in the chat. The last three orders are read directly from the order service, because no MCP tool lists orders.
- **Provider.** `provider.py` defines one `stream` method. `gemini.py` implements it with `gemini-3.5-flash-lite`. If that is overloaded, over its limit or silent for ten seconds, the reply comes from `gemini-3.8-flash` or `gemini-3.6-flash`. Each reply records which models it used. Another provider needs one more class.
- **Outage.** If no model answers, the waiting preview is cancelled, because the message may have asked for a change that was not made.
- **Closed page.** A turn runs in the background, so an approved order is finished and recorded even if the browser leaves.
- **One process.** The check that stops two turns at once in a conversation is held in memory. Ordering safety does not depend on it.

## Web app

`frontend/` holds pages and no commerce rules. Prices, totals, delivery times, warnings and refusals are shown as the backend sends them.

- **Session.** The browser calls only `/api` on the web app. A route there forwards to the backend and keeps the token in an httpOnly cookie, so page scripts cannot read it. It adds no other logic.
- **One cart.** After every change, from a page or from Genie, the cart shown is the one the backend returned.
- **Live updates.** Chat replies and order status are read as Server-Sent Events. If the tracking stream drops, the page reconnects with growing pauses.
- **Voice.** The browser's own speech recognition and speech output. The words appear in the message box to be checked before sending, unless the user turns on sending at once. Without support or permission, typing still works.

## Memory and suggestions

- **Usual orders** are worked out from real orders that were not cancelled, so one cannot be invented. The user can edit, forget or switch them off. Ordering one goes through the same cart checks as any dish.
- **Suggestions** are ordinary search results for dishes that suit the time of day, so profile rules always apply. Weather comes from Open-Meteo. If it does not answer, no weather is shown and only the time counts.

## Risks

| Risk | Handling |
| --- | --- |
| Some sample intents cannot be met literally by the data | Listed in EVALUATION.md. The agent must say so and offer an alternative |
| Evaluators testing between 02:00 and 10:00 India time, when everything is closed | Documented in the README, errors state the opening hours, and pre-orders are taken. `ENFORCE_OPEN_HOURS=false` removes the risk |
| Model variance in agent scores | Safety is enforced outside the model, and evaluation reports pass rates over repeated runs |
| Two `place_order` calls at once | Row lock plus the unique key |
| Hosting that sleeps when idle stalls status progression | Transitions are due times in the database, so a late worker catches up |
