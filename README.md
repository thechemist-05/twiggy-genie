# Twiggy Genie

Order food by saying what you feel like, in English or Hinglish. Genie searches restaurants, fills the cart, shows a full preview, and orders only after you say yes.

**[Open the live site](https://twiggy-genie-sage-psi.vercel.app)** · [Connect an MCP client](MCP_DOCUMENTATION.md) · [REST API](API_DOCUMENTATION.md) · [How it was evaluated](EVALUATION.md)

![The home page suggests a dish for the time of day](docs/images/home.png)

## What it does

- **Genie, the chat assistant.** Understands requests such as "kuch spicy under 300", remembers what you said earlier in the chat, and shows each step as it works.
- **Diet, allergy and budget rules that hold.** They are enforced in the backend, not in a prompt, so no wording can talk Genie past them.
- **Nothing ordered by accident.** Every order needs a preview and an explicit yes. A changed cart or price voids the preview, and orders above ₹2,000 are confirmed twice.
- **Live tracking.** The order page updates by itself, from placed to delivered.
- **Pre-orders.** A closed restaurant takes orders for later, up to seven days ahead.
- **Order memory, weather-aware suggestions and voice input.**
- **An MCP server.** Claude, Cursor or any other MCP client can search, preview, order and track with the same rules, through eight tools.

| Genie prepares an order | The order, live | On a phone |
| --- | --- | --- |
| ![Genie showing an order preview and asking for approval](docs/images/genie.png) | ![An order accepted by the restaurant](docs/images/tracking.png) | <img src="docs/images/phone.png" alt="A restaurant menu on a phone" width="220"> |

## How it works

```mermaid
flowchart LR
  Web[Web app<br/>Next.js] -->|REST, live streams| API[REST API<br/>FastAPI]
  Client[Claude, Cursor or<br/>another MCP client] -->|HTTP + token| MCP["/mcp<br/>8 tools"]
  API --> Genie[Genie agent] -->|as an MCP client, with the user's token| MCP
  Genie --> LLM[Gemini]
  API --> Rules[Commerce services<br/>every rule lives here]
  MCP --> Rules --> DB[(PostgreSQL)]
```

Genie has no private way in. It uses the same MCP tools as any outside client, with the signed-in user's own token.

| Part | Built with |
| --- | --- |
| Web app | Next.js 16, React 19, TypeScript, Tailwind CSS 4 |
| Backend | Python 3.13, FastAPI, Pydantic, SQLAlchemy, Alembic |
| Agent and tools | Google Gemini, the official MCP Python SDK |
| Data | PostgreSQL |
| Hosting | Vercel and Neon |
| Tests | pytest against real PostgreSQL, Playwright in Chrome |

## Results

In the latest full evaluation, with `gemini-3.5-flash-lite`, Genie passed 39 of the 40 supplied requests and 17 of 17 extra cases. Two faults found by reading that run were fixed afterwards, and no full run has been made since. [EVALUATION.md](EVALUATION.md) has both runs, the method and its limits.

## Good to know

- The 120 restaurants and 3,000 dishes come from a supplied dataset. Orders are not sent to real restaurants, and no payment is taken.
- The live site shares Gemini's free allowance of 500 requests a day among all visitors. When it runs out, Genie pauses until the next day, and ordering without Genie still works.
- Voice input depends on the browser's speech recognition. It has been tested with a stand-in, not yet with a real microphone.

## Run it

The shortest way, on Windows, macOS or Linux. It needs [Node.js](https://nodejs.org) 22 and either Python or [uv](https://docs.astral.sh/uv/). It brings its own PostgreSQL.

```bash
cd local
npm install
npm start                 # then open http://localhost:3000
```

For Genie, put `GEMINI_API_KEY=your-key` in a file named `.env` in the project folder first.

### For development

You need Python 3.13, [uv](https://docs.astral.sh/uv/) and PostgreSQL 16. The database role needs `CREATEDB` to run the tests.

```bash
cp .env.example .env      # set the password in both lines
docker compose up -d db   # or use your own PostgreSQL and edit DATABASE_URL
make install
make seed                 # migrates, imports, writes reports/
make serve                # http://localhost:8000, interactive docs at /docs
make check                # lint, types, tests
make web                  # in a second terminal: the web app at http://localhost:3000
make web-check            # lint, types, build, browser tests in Chrome
```

The web app needs Node.js 22. It finds the backend at `BACKEND_URL`, which defaults to `http://127.0.0.1:8000`.

Or, without Python installed: `docker compose up --build`, which migrates, seeds and serves in containers. This path has not been run yet: the build environment could not download the base images. Only the compose file's syntax has been checked.

`make seed` can be repeated safely. It exits with status 1 if any record was rejected, after saving the valid ones.

## Try the API

```bash
TOKEN=$(curl -s localhost:8000/api/eval/token -H 'content-type: application/json' \
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Bengaluru","budget":500}' | jq -r .token)
curl -s localhost:8000/api/restaurants -G -H "Authorization: Bearer $TOKEN" \
  -d max_price=300 -d min_spice=3 -d max_eta_minutes=30 | jq
```

Set `GEMINI_API_KEY` in `.env` to use Genie. The key this was built with, on Google's free plan, allows 500 requests a day on the main model, `gemini-3.5-flash-lite`. A reply uses 2 to 5. Then:

```bash
curl -N localhost:8000/api/chat -H "Authorization: Bearer $TOKEN" -H 'content-type: application/json' \
  -d '{"message":"order something spicy under 300"}'
```

**Restaurants keep India hours.** 108 of 120 open 10:00 to 23:00 and 12 open 18:00 to 02:00. Between 02:00 and 10:00 India time nothing can be delivered straight away, and API search returns nothing unless `open_only=false`. A closed restaurant still takes pre-orders. To run at any hour, set `ENFORCE_OPEN_HOURS=false`. The nine restaurants marked closed in the dataset have no reopening time, so they take no orders and no pre-orders either way.

**Pre-orders.** At checkout, choose a delivery day and time, up to seven days ahead. The order waits in a queue of its own and goes to the restaurant five minutes before cooking has to start. Until then its time and dishes can be changed, and it can be cancelled until cooking starts. The rules are in [ARCHITECTURE.md](ARCHITECTURE.md#pre-orders).

**The restaurant's queue.** `/kitchen` in the web app shows one restaurant its active orders and its pre-orders to come. It opens with that restaurant's key, made with `npm run kitchen-key R001` in `local/`, or `uv run python -m app.kitchen_key R001` in `backend/`. The key is shown once, and making a new one ends the old one.

## Documents

- [ARCHITECTURE.md](ARCHITECTURE.md): stack, diagrams, entity relationships, domain rules, risks
- [API_DOCUMENTATION.md](API_DOCUMENTATION.md): the REST contract
- [MCP_DOCUMENTATION.md](MCP_DOCUMENTATION.md): connecting clients, tools, errors
- [SECURITY.md](SECURITY.md): threats and controls
- [EVALUATION.md](EVALUATION.md): how Genie is scored, the results and their limits
- [DEPLOYMENT.md](DEPLOYMENT.md): settings, Vercel, containers, checks after deploying
- [PLAN.md](PLAN.md): phases, requirements coverage and phase reports
- [reports/IMPORT_REPORT.md](reports/IMPORT_REPORT.md): result of the last dataset import

## Layout

```
backend/
  app/domain/      vocabularies and pure rules
  app/repositories/ database queries
  app/services/    commerce rules, the only place they live
  app/api/         REST routes
  app/mcp_server/  the eight MCP tools
  app/agent/       Genie: model interface, conversation loop, order gate
  app/models/      SQLAlchemy models
  app/ingest/      dataset import
  migrations/      Alembic
  evals/           the 57 scored conversations
  tests/           run against real PostgreSQL
frontend/
  app/             pages, and the route that forwards /api to the backend
  components/      what the pages are made of
  lib/             API client, cart state, chat stream, voice
  tests/           browser tests, desktop and phone sizes
local/             one-command runner with its own PostgreSQL
data/raw/          the supplied dataset, unmodified
docs/images/       screenshots of the live site
reports/           import report and evaluation results
```
