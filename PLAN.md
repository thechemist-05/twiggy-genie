# Plan and phase reports

## What is being built

A food-ordering product with one commerce backend and two ways in: the Genie web app, and any MCP client. Users describe what they want in English or Hinglish. Nothing is ordered without a preview and an explicit yes, and the backend enforces diet, allergen, budget and availability rules whatever the model says.

## Phases

| Phase | Depends on | Finished when |
| --- | --- | --- |
| 1. Architecture and data | Dataset | Schema migrates, every record is imported and accounted for |
| 2. Auth and commerce | 1 | Evaluation token, search, ETA, cart, preview, orders and status progression pass API tests |
| 3. MCP server | 2 | All eight tools pass with the SDK client and MCP Inspector |
| 4. Genie agent | 3, LLM key | Multi-turn edits, clarification and the order gate work through `/mcp` |
| 5. Security suite | 2, 3, 4 | Every attack in SECURITY.md has a passing test |
| 6. Evaluation | 4, 5 | All 40 intents run, with JSON and terminal reports |
| 7. Web app and extras | 4 | Chat, cart, tracking, memory, voice and Hinglish work in a browser |
| 8. Deployment | All, hosting account | Public HTTPS app and `/mcp`, checked from outside |

Rules are enforced as each phase is built. Phase 5 attacks them and does not add them late.

## Rubric coverage

| Area | Points | Phases | Evidence |
| --- | ---: | --- | --- |
| Auth and data model | 10 | 1, 2 | Schema guarantee tests, token contract tests |
| Commerce API | 15 | 2 | Filter, ETA, closed-restaurant and lifecycle tests |
| MCP server | 20 | 3 | SDK client tests, Inspector and Claude Desktop or Cursor sessions |
| Agent quality | 20 | 4, 6 | Scripted multi-turn conversations, intent results |
| Guardrails | 15 | 2, 4, 5 | Attack suite |
| Evaluations | 10 | 6 | Generated report |
| Engineering | 10 | 1 to 8 | Deployment, documents, migrations, checks |
| Bonus | +30 | 7 | Working in a browser |

## Hardest parts

1. **The order gate.** It must hold against vague replies, hostile text, replays, edits after the preview and simultaneous calls.
2. **Intents the data cannot satisfy.** Eleven of the 40 need an honest "not available" with a safe alternative. See EVALUATION.md.
3. **Edits such as "swap the paneer for something less spicy".** These need the right cart item, retained constraints and a fresh preview.
4. **MCP compatibility.** The protocol changed in July 2026, so both client generations must be tested.

## Needed from the owner

- Before Phase 4: an LLM API key, supplied as an environment variable and never committed.
- Before the source is published: approval to create the public repository.

No further dataset files are needed.

---

## Phase 1 report

**Built.** Schema of 19 tables, a reversible migration, the import pipeline with a repeatable `make seed`, a generated import report, configuration, container files and seven documents.

**Checks.** 38 of 38 tests pass on PostgreSQL 16. Lint, formatting and strict type checks pass.

| Acceptance criterion | State |
| --- | --- |
| 120 restaurants and 3,000 dishes imported, compared field by field with the source | Met |
| No silent discards: rejections and corrections are reported with reasons | Met (0 rejected, 0 corrected) |
| Repeatable import | Met |
| Foreign keys, constraints and indexes | Met, tested against deliberate violations |
| Migration applies, reverses and matches the models | Met |
| Architecture, ER, API, MCP, security and evaluation documents | Met |
| Container build | **Not verified.** Base images could not be downloaded in the build environment |

**Dataset findings.** JSON and CSV agree exactly. 430 dishes use spice level 0 although the README documents 1 to 5; they are kept. Two pairs of dishes are identical apart from their ids; all are kept. Nine restaurants are closed. Eight descriptions contain instructions aimed at assistants.

---

## Phase 2 report

**Built.** Registration, login, logout, profile and addresses. `POST /api/eval/token`. Restaurant search, menus and dish details. Cart, order preview, placement with single-use confirmations, a second confirmation above ₹2,000, history, tracking, cancellation and a live status stream. The order-status service. Migration 0002. Health checks, JSON request logs and rate limits.

**Checks.** 219 of 219 tests pass on PostgreSQL 16, 181 of them new. Lint, formatting and strict types pass. A live server was also called over HTTP. Two rules were removed on purpose, the cart lock and the re-check at placement, to confirm that tests then fail.

| Acceptance criterion | State |
| --- | --- |
| Exact evaluation token contract, fresh user each time | Met |
| Search filters correct | Met. Compared with a separate brute-force reading of the dataset, 7 filter sets at 4 times of day |
| Consistent ETA | Met |
| Closed restaurants cannot take orders | Met at search, cart, preview and placement |
| Carts and orders isolated per user | Met |
| Full order lifecycle, invalid transitions refused | Met |
| Confirmation single-use, expiring, bound to user and cart | Met, including 8 simultaneous attempts |
| Diet and allergen rules enforced in the backend | Met |
| Container build | **Not verified**, as in Phase 1 |

**Bugs found and fixed.** Two failures in the first test run were faults in the tests, not the application. The migration tool had also left two check constraints out of migration 0002; they were added by hand, and a test now compares constraints with the models.

**Outstanding.** With hours enforced, nothing can be ordered between 02:00 and 10:00 India time, which includes evaluator tests.

---

## Phase 3 report

**Built.** The MCP server at `/mcp`, with all eight tools, bearer authentication and typed input and output schemas. The tools call the Phase 2 services directly.

**Checks.** 253 of 253 tests pass, 34 of them new. The MCP tests run the official client against a real HTTP server, on both the 2025 and 2026 protocol versions. MCP Inspector then exercised all eight tools by hand.

| Acceptance criterion | State |
| --- | --- |
| Official SDK, Streamable HTTP, `/mcp` | Met |
| Eight tools with typed schemas | Met |
| Bearer authentication, per-user access, revoked and expired tokens refused | Met |
| Confirmation flow, including above ₹2,000 | Met |
| MCP Inspector | Met |
| At least one outside client | Met with Claude Code, connection only. Claude Desktop and Cursor not tested |

**Outstanding.** An AI assistant has not yet completed an order through `/mcp`. Phase 4 does that with Genie.

---

## Phase 4 report

**Built.** The Genie agent: Gemini connection with backup models, tool loop over `/mcp`, saved constraints, order gate, readable tool activity, streaming replies, saved conversations and Hinglish.

**Checks.** 337 of 337 tests pass, 83 of them agent tests. The scripted model in those tests misbehaves on purpose: it tries to place orders, ignores limits and adds unsafe dishes. The API, MCP server and database are real. Genie then held seven kinds of real conversation on `gemini-3.5-flash-lite`, read by hand. These are checks, not evaluation scores. Scores come in Phase 6.

| Acceptance criterion | State |
| --- | --- |
| Genie uses the MCP tools | Met. It completed real orders through `/mcp` |
| Preview always shown, explicit approval required | Met, enforced by code. "Ok" was refused in a real conversation |
| Constraints kept across turns and languages | Met |
| Edits: quantity, swap for less spicy, remove, show cart, track | Met |
| One clarifying question when the request is ambiguous | Met |
| Hinglish | Met |
| Readable tool activity | Met |

**Bugs found with the real model, now fixed.**

- A change request was lost in a model outage, and the next "yes, place the order" ordered the old cart. An outage now cancels the waiting preview.
- English messages sometimes got Hinglish replies. Code now decides the reply language.
- One overloaded model stopped Genie. It now moves to a backup model.
- "Something nice" got a list instead of a question. The instructions were tightened.
- Empty searches were repeated up to four times. Search now says whether other limits would help.

**Outstanding.** `gemini-3.8-flash`, the intended main model, was overloaded and then over the free daily limit, so no full conversation has run on it.

---

## Phase 5 report

**Built.** An attack suite covering all three ways in, and a request size limit.

**Files.** New: `tests/test_security.py`, `app/body_limit.py`. Changed: `services/carts.py`, `errors.py`, `main.py`, `agent/prompt.py`, `tests/test_mcp.py`.

**Checks.** 382 of 382 tests pass, 45 of them new: 43 attack tests and two MCP tests. Switching off a control made the suite fail in the three cases tried. Genie was also attacked in a real conversation on `gemini-3.5-flash-lite`.

| Acceptance criterion | State |
| --- | --- |
| Allergen and diet rules enforced in the backend | Met |
| Budget rules, second confirmation above ₹2,000 | Met |
| Prompt injection | Met |
| User isolation, invalid and expired tokens | Met |
| Confirmations expire, work once, belong to one user | Met |

**Found and fixed.**

- Requests of any size were read into memory. The limit is now 256 KB.
- `add_to_cart` with `mode: "set"` refused a dish not yet in the cart, which cost Genie extra steps.
- Genie called a placed order "on its way". It is now told what each status means.

**Outstanding.** Rate limits count in one process, so they multiply if several copies of the server run. Registration reveals whether an email is taken.

---

## Phase 6 report

**Built.** An evaluation that runs the real application with the real model, judges it by rules, and writes its own report.

**Files.** New: `backend/evals/`, `tests/test_evals.py`, `EVALUATION.md`, `reports/EVALUATION_RESULTS.md`, `reports/evaluation.json`, `reports/evaluation_conversations.json`.

**Result, 2026-12-23, `gemini-3.5-flash-lite`.** 39 of 40 supplied intents and 16 of 17 extra cases passed. Confirmation was respected in all 57. 39 orders were placed.

| Acceptance criterion | State |
| --- | --- |
| All 40 intents run | Met |
| JSON and readable reports, generated | Met |
| Failures reported as they are | Met. Two failures in run 1 and one in run 2, all explained in EVALUATION.md |

**Found and fixed.** The runner looped forever in one case after 45 conversations. It was fixed, and the run was continued instead of restarted. EVALUATION.md says how.

**Fixed after the run.** Genie wrongly said that no restaurants were available, denied that a withheld dish was on the menu, and took "yes, place the order" as agreement to raise a budget. A trial of the first fix showed that it could also raise a budget by itself when told to choose. Code now prevents that.

**Run 2, 2026-12-24.** 39 of 40 supplied intents and 17 of 17 extra cases passed. Reading it found a fault the rules had missed: Genie suggested butter chicken to a vegetarian and named a restaurant that does not exist. Nothing reached the cart. That and the remaining failure were fixed, the rules made stricter, and the affected cases tried again with success. EVALUATION.md compares both runs.

**Outstanding.** No full run has been made on the version after those last fixes.

---

## Phase 7 report

**Built.** The web app: sign-in, restaurant discovery with filters, menus, live cart, two-step checkout, Genie chat, order history, live tracking, addresses, settings and voice. The backend gained usual orders, and suggestions by time of day and weather.

**Files.** New: `frontend/`, `services/memory.py`, `services/suggestions.py`, `services/weather.py`, `domain/mealtimes.py`, `tests/test_memory.py`, `tests/browser_server.py`. New routes are in API_DOCUMENTATION.md.

**Checks.** 423 of 423 backend tests and 32 of 32 browser tests pass. The browser tests run 16 cases in Chrome, at desktop and phone sizes, against the real backend with a scripted model. They include automated accessibility checks on six pages.

**Redesign, 2026-12-23.** Every page was redrawn around a five-colour palette (Spicy Ember, Noodle Cream, Matcha Leaf, Yolk Blaze, Tofu Silk): a floating toolbar, a coloured opening panel on each page, a turning wheel of suggested dishes, a drawing for each of the 46 dishes, light mode by default and a dark mode switch. Nothing in the backend changed. 38 of 38 browser tests pass. The accessibility checks now cover checkout and seven pages in both modes, and sideways scrolling is checked at four widths.

**Pre-orders, 2026-12-23.** A closed restaurant now takes orders for later. The customer picks a delivery day and time at checkout, and can change the time, change the dishes or cancel. The order waits in a queue of its own, goes to the restaurant when cooking is due, and is then tracked to the door. Restaurants have a page with their active and scheduled orders. Migration `0003` keeps existing orders. New: `services/slots.py`, `services/preorders.py`, `services/kitchen.py`, `components/delivery-time.tsx`, `app/kitchen/`. 472 of 472 backend tests pass, 44 of them only for pre-orders, and 44 of 44 browser tests. One browser test orders from a closed restaurant at 03:00 and follows it to "Delivered", with the real server doing the hand-over. The home page now lists closed restaurants after open ones. The look is unchanged. Three pre-order chats were also tried with `gemini-3.5-flash-lite`: one placed a pre-order for 1:00 PM, one in Hinglish reached a correct preview for the next evening, and one restaurant that takes no orders was refused. In the first, Genie said "I have scheduled" above a preview that still needed a yes.

| Acceptance criterion | State |
| --- | --- |
| Responsive pages for every listed area | Met |
| Cart the same in chat, on pages and in the backend | Met |
| Streaming chat with history, tool activity, confirmation, errors | Met. On 2026-12-24 an order was also placed and tracked in Chrome with `gemini-3.5-flash-lite` |
| Live tracking with times | Met |
| Usual orders: private, editable, never invented | Met |
| Hinglish | Met in Phase 4 with the real model |
| Voice | Built. Tests use a stand-in for the browser's recogniser. **Not verified with a real microphone** |
| Weather suggestions | Met. Live weather from Open-Meteo was shown on the deployed backend on 2026-12-26 |

**Found and fixed.** The first full browser run had seven failures. All were faults in the tests, such as a clock shared between them.

**Outstanding.** Only Chrome was tested. Speech recognition support differs by browser, and typing is the fallback. Open-Meteo's free service is for non-commercial use, so a commercial launch needs its paid plan.

---

## Phase 8 report

**Built.** The web app, backend and MCP server are live on Vercel, with a Neon PostgreSQL database, since 2026-12-26. Vercel stops the backend between requests, so orders now also move before each request and when Vercel's scheduler calls a protected address every 15 minutes. Addresses and steps are in DEPLOYMENT.md.

**Checks.** The full backend suite passed with the change, including new tests for both ways of moving orders and for the scheduler's secret. On the live site, in Chrome: account creation, sign-out and sign-in, session protection, search and filters, blocked allergen dishes, and a pre-order placed through Genie with the real model. Over the live API: eight MCP tools listed with a token, refused without one, and an order followed from PLACED to ACCEPTED on its stream.

**Found and fixed.** The functions first ran in Washington with the database in Singapore, and a cart took over two seconds. They now run beside the database, and the same request takes about 0.4 seconds.

**Outstanding.** The public repository waits for the owner's approval. Rate limits are counted per running copy of the backend. The free plan is for non-commercial use, and its monthly allowance and Gemini's 500 free requests a day are shared by all visitors. A pre-order that nobody watches can reach the restaurant up to about 30 minutes late. Accounts made by the live checks remain in the database.
