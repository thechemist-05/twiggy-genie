# Twiggy Genie

Food ordering in plain language, from the Genie web app or from any MCP client. One commerce backend serves both. Dietary, allergen, budget and confirmation rules are enforced in that backend, not in a prompt.

## Status

| Phase | Scope | State |
| --- | --- | --- |
| 1 | Architecture, schema, migrations, dataset import | **Complete** |
| 2 | Authentication and commerce API | **Complete** |
| 3 | MCP server | **Complete** |
| 4 | Genie agent | Complete, tested with `gemini-3.5-flash-lite` |
| 5 | Security test suite | Not started |
| 6 | Evaluation framework | Not started |
| 7 | Web app, voice, Hinglish, tracking | Not started |
| 8 | Deployment | Not started |

The REST API and the MCP server at `/mcp` work. To connect Claude, Cursor or MCP Inspector, see [MCP_DOCUMENTATION.md](MCP_DOCUMENTATION.md).

## Run it

You need Python 3.13, [uv](https://docs.astral.sh/uv/) and PostgreSQL 16. The database role needs `CREATEDB` to run the tests.

```bash
cp .env.example .env      # set the password in both lines
docker compose up -d db   # or use your own PostgreSQL and edit DATABASE_URL
make install
make seed                 # migrates, imports, writes reports/
make serve                # http://localhost:8000, interactive docs at /docs
make check                # lint, types, tests
```

Or, without Python installed: `docker compose up --build`, which migrates, seeds and serves in containers. This path has not been run yet: the build environment could not download the base images. Only the compose file's syntax has been checked.

`make seed` can be repeated safely. It exits with status 1 if any record was rejected, after saving the valid ones.

## Try it

```bash
TOKEN=$(curl -s localhost:8000/api/eval/token -H 'content-type: application/json' \
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Bengaluru","budget":500}' | jq -r .token)
curl -s localhost:8000/api/restaurants -G -H "Authorization: Bearer $TOKEN" \
  -d max_price=300 -d min_spice=3 -d max_eta_minutes=30 | jq
```

Set `GEMINI_API_KEY` in `.env` to use Genie. Google's free plan allows 20 requests a day on `gemini-3.8-flash` and a reply uses 2 to 5, so regular use needs billing on the key. Then:

```bash
curl -N localhost:8000/api/chat -H "Authorization: Bearer $TOKEN" -H 'content-type: application/json' \
  -d '{"message":"order something spicy under 300"}'
```

**Restaurants keep India hours.** 108 of 120 open 10:00 to 23:00 and 12 open 18:00 to 02:00. Between 02:00 and 10:00 India time nothing can be ordered, and search returns nothing unless `open_only=false`. To run at any hour, set `ENFORCE_OPEN_HOURS=false`. The nine restaurants marked closed stay closed either way.

## Documents

- [PLAN.md](PLAN.md): phases, rubric coverage, phase reports
- [ARCHITECTURE.md](ARCHITECTURE.md): stack, diagrams, entity relationships, domain rules, risks
- [API_DOCUMENTATION.md](API_DOCUMENTATION.md): REST contract
- [MCP_DOCUMENTATION.md](MCP_DOCUMENTATION.md): connecting clients, tools, errors
- [SECURITY.md](SECURITY.md): threats and controls
- [EVALUATION.md](EVALUATION.md): how the sample intents will be scored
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
  tests/           run against real PostgreSQL
data/raw/          the official dataset, unmodified
reports/           generated import report
```

Later phases add `evals/` and `frontend/`.
