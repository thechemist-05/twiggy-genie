# Twiggy Genie

Food ordering in plain language, from the Genie web app or from any MCP client. One commerce backend serves both. Dietary, allergen, budget and confirmation rules are enforced in that backend, not in a prompt.

## Status

| Phase | Scope | State |
| --- | --- | --- |
| 1 | Architecture, schema, migrations, dataset import | **Complete** |
| 2 | Authentication and commerce API | Not started |
| 3 | MCP server | Not started |
| 4 | Genie agent | Not started |
| 5 | Security test suite | Not started |
| 6 | Evaluation framework | Not started |
| 7 | Web app, voice, Hinglish, tracking | Not started |
| 8 | Deployment | Not started |

There is no HTTP service to call yet. The API and MCP documents are the contracts that Phases 2 and 3 implement.

## Run it

You need Python 3.13, [uv](https://docs.astral.sh/uv/) and PostgreSQL 16. The database role needs `CREATEDB` to run the tests.

```bash
cp .env.example .env      # set the password in both lines
docker compose up -d db   # or use your own PostgreSQL and edit DATABASE_URL
make install
make seed                 # migrates, imports, writes reports/
make check                # lint, types, tests
```

Or, without Python installed: `docker compose up --build`, which migrates and seeds inside a container. This path has not been run yet: the build environment could not download the base images. Only the compose file's syntax has been checked.

`make seed` can be repeated safely. It exits with status 1 if any record was rejected, after saving the valid ones.

## Documents

- [PLAN.md](PLAN.md): phases, rubric coverage, phase reports
- [ARCHITECTURE.md](ARCHITECTURE.md): stack, diagrams, entity relationships, domain rules, risks
- [API_DOCUMENTATION.md](API_DOCUMENTATION.md): REST contract
- [MCP_DOCUMENTATION.md](MCP_DOCUMENTATION.md): tool contracts
- [SECURITY.md](SECURITY.md): threats and controls
- [EVALUATION.md](EVALUATION.md): how the sample intents will be scored
- [reports/IMPORT_REPORT.md](reports/IMPORT_REPORT.md): result of the last import

## Layout

```
backend/
  app/domain/      vocabularies and pure rules
  app/models/      SQLAlchemy models
  app/ingest/      dataset import
  migrations/      Alembic
  tests/           run against real PostgreSQL
data/raw/          the official dataset, unmodified
reports/           generated import report
```

Later phases add `backend/app/{repositories,services,api,mcp_server,agent}`, `evals/` and `frontend/`.
