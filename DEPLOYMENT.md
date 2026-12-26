# Deployment

Three parts: PostgreSQL 16, the backend and the web app. The backend serves the REST API and `/mcp`. The web app is what people open. Both need a public HTTPS address: evaluators and MCP clients call the backend directly.

## What each part needs

| | Backend | Web app |
| --- | --- | --- |
| Build | `backend/Dockerfile`, from the repository root | `frontend/Dockerfile`, from `frontend/` |
| Start | `start.sh`: migrates, imports the dataset, serves | `node server.js` |
| Health check | `/readyz`, which also checks the database | `/welcome` |
| Memory | 512 MB | 512 MB |

`start.sh` can run at every start: migrations and the import change nothing the second time. The import does restore the dataset's prices, menus and open flags. On an always-on host, run **one** backend instance. Rate limits and the check for two chat turns at once are held in memory.

## Settings

| Name | Part | Value |
| --- | --- | --- |
| `DATABASE_URL` | Backend | As the host gives it. `postgres://` and `postgresql://` both work |
| `GEMINI_API_KEY` | Backend | Secret. Without it, everything but Genie works |
| `PUBLIC_URL` | Backend | The backend's public address |
| `PORT` | Both | Usually set by the host |
| `TRUSTED_PROXIES` | Both | How many proxies the host puts in front. The backend's default is 0 and the web app's is 1. With 0 behind a proxy, all direct callers share one rate limit. Too high a number lets callers forge their address |
| `PROXY_SECRET` | Both | Secret, the same in both: `openssl rand -hex 32`. Lets the backend limit each web visitor separately |
| `BACKEND_URL` | Web app | The backend's address, private if the host offers one |

Keep the secrets in the host's secret store. `.env.example` lists the optional settings. Do not set `INSECURE_COOKIES` on a public host: it lets the session cookie travel without HTTPS.

## Vercel

Live since 2026-12-26: web app https://twiggy-genie-sage-psi.vercel.app, backend and MCP https://twiggy-genie-api-eosin.vercel.app (`/mcp`).

Two Vercel projects, made from this one folder: `backend` and `frontend` are their root directories. The database is Neon PostgreSQL. Each project reads its own `vercel.json`. The backend's build runs `vercel-build.sh`, which migrates the database and imports the dataset.

Backend settings, besides the ones above:

| Name | Value |
| --- | --- |
| `ORDER_STATUS_ON_REQUEST` | `true`. Vercel runs the backend only during requests, so there is no background thread |
| `CRON_SECRET` | Secret, at least 16 characters. Vercel's scheduler sends it |
| `INTERNAL_MCP_URL` | The backend's public address with `/mcp` at the end |
| `PREORDER_GRACE_MINUTES` | `45`. See below |
| `TRUSTED_PROXIES` | `1` |

Set each project's function region to `sin1`, beside the database, in the project's settings (`resourceConfig.functionDefaultRegions`): the `regions` line in `vercel.json` was not applied to the first deployment, and every database step then crossed the world. A Neon plan and region are chosen when it is added: `vercel integration add neon --meta region=sin1 --meta auth=false --billing-plan free_v3 -e production`.

Deploy from the repository root, linked to one project at a time: `vercel link --project twiggy-genie-api`, then `vercel deploy --prod`, and the same for `twiggy-genie`.

What differs from an always-on server:

- **Orders move** before each request, and every 15 minutes through Vercel Schedules. On the free plan each scheduled run may come up to 15 minutes late, so a pre-order that nobody is looking at can reach the restaurant up to about 30 minutes late. It is then still handed over, not cancelled, because the grace is 45 minutes.
- **Rate limits and the check for two chat turns at once** are counted in each running copy of the backend. Under load Vercel runs several, so the effective limit is higher. Order safety does not depend on this: confirmations are single-use in the database.
- **Live order pages** reconnect every 5 minutes, the longest a request may last. Each open page keeps the backend running, which uses the free plan's monthly allowance.
- The free plan is for personal, non-commercial use.

## Everything on one machine

```bash
cp .env.example .env     # set the password in both lines
docker compose up --build
```

The web app is then at http://localhost:3000. Not yet run: the build machine could not download the base images. The commands inside both images were run without Docker, and worked.

## After deploying

```bash
BACKEND=https://your-backend
curl -s $BACKEND/readyz
TOKEN=$(curl -s $BACKEND/api/eval/token -H 'content-type: application/json' \
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Bengaluru","budget":500}' | jq -r .token)
npx @modelcontextprotocol/inspector --cli $BACKEND/mcp --transport http \
  --header "Authorization: Bearer $TOKEN" --method tools/list
```

Then, in the web app: create an account, add a dish, place an order and watch the status change without reloading. Ask Genie for something, and check that its reply appears word by word. If it arrives all at once, a proxy is holding back the stream.

Remember that between 02:00 and 10:00 India time only pre-orders are taken, unless `ENFORCE_OPEN_HOURS=false`.
