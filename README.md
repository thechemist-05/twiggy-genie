# Twiggy Genie

Food ordering in plain language, from the Genie web app or from any MCP client. One commerce backend serves both. Dietary, allergen, budget and confirmation rules are enforced in that backend, not in a prompt.

## Status

| Phase | Scope | State |
| --- | --- | --- |
| 1 | Architecture, schema, migrations, dataset import | **Complete** |
| 2 | Authentication and commerce API | **Complete** |
| 3 | MCP server | **Complete** |
| 4 | Genie agent | Complete, tested with `gemini-3.5-flash-lite` |
| 5 | Security test suite | Complete |
| 6 | Evaluation framework | Complete. Run 2: 39 of 40 supplied intents and 17 of 17 extra cases passed. Two faults found in it were fixed afterwards. See [EVALUATION.md](EVALUATION.md) |
| 7 | Web app, voice, Hinglish, tracking | Built and tested in Chrome. Real speech and live weather not yet checked |
| 8 | Deployment | In progress on Vercel. The backend is reworked for it and builds with its tool. Nothing is live yet |

The REST API and the MCP server at `/mcp` work. To connect Claude, Cursor or MCP Inspector, see [MCP_DOCUMENTATION.md](MCP_DOCUMENTATION.md).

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

## Try it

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

- [PLAN.md](PLAN.md): phases, rubric coverage, phase reports
- [ARCHITECTURE.md](ARCHITECTURE.md): stack, diagrams, entity relationships, domain rules, risks
- [API_DOCUMENTATION.md](API_DOCUMENTATION.md): REST contract
- [MCP_DOCUMENTATION.md](MCP_DOCUMENTATION.md): connecting clients, tools, errors
- [SECURITY.md](SECURITY.md): threats and controls
- [DEPLOYMENT.md](DEPLOYMENT.md): settings, containers, checks after deploying
- [EVALUATION.md](EVALUATION.md): how Genie is scored, the latest results and their limits
- [reports/IMPORT_REPORT.md](reports/IMPORT_REPORT.md): result of the last import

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
data/raw/          the official dataset, unmodified
reports/           generated import report
```
