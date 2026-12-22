# Security

Rules live in the backend services, with the database as a second line. The prompt is not a control.

| Threat | Control | State |
| --- | --- | --- |
| Order without approval, or a replayed confirmation | Service checks, and in the database a foreign key, NOT NULL and UNIQUE on `orders.confirmation_id` | Built, tested |
| Cross-user carts, addresses, orders, confirmations | Every query filters by the token's user; composite foreign keys with `user_id` | Built, tested |
| Diet or allergen conflict | One rule used by search, cart, preview and placement | Built, tested |
| Missing allergen data read as safe | `dishes.allergens_known`; unlabelled allergens are refused as unverifiable | Built, tested |
| Cart, price, menu, profile or address changed after preview | Confirmation bound to cart version and a fingerprint; every rule runs again at placement | Built, tested |
| Simultaneous `place_order` calls | Cart row lock in one transaction, plus the unique key | Built, tested with 8 threads |
| Order above ₹2,000 slipping through | A second, separate confirmation id | Built, tested |
| Stolen database reveals logins | Argon2id passwords; tokens and confirmation ids are 256-bit random values stored as SHA-256 digests. A chat waiting for approval also keeps its confirmation id readable for up to ten minutes; it is useless without that user's token | Built, tested |
| Password guessing, token-endpoint abuse | Rate limits by address and by account | Built, tested. Counters live in one process, so several replicas would each allow the limit |
| Finding out which emails have accounts | Login gives the same reply and does the same hashing work. Registration does reveal a taken email | Partly closed |
| Instructions hidden in restaurant descriptions | No response contains a description. Import also flags them, currently 8 of 120 | Built, tested in REST, MCP and the agent |
| Agent places an order on a vague message | The model is never given `place_order`. Code places the order after checking the user's own words | Built, tested with a scripted hostile model and in real conversations |
| Very large requests | Bodies over 256 KB are refused before parsing | Built, tested |
| Page scripts stealing the web session | The token is in an httpOnly, SameSite=Lax cookie, Secure in production. Text from the model or a menu is never inserted as HTML | Built, tested in a browser |
| Another site using the web session | Changes made with the cookie need an `Origin` that matches the site | Built, tested in a browser |
| Secrets in logs | Bodies, tokens and confirmation ids are never logged, and validation errors omit the rejected input | Built, tested |

An outside MCP client decides for itself when to call `place_order`. The backend can require a valid preview, but it cannot see whether a person agreed. The tool descriptions say to ask, `place_order` is marked destructive, and clients such as Claude Desktop show their own approval prompt.

## The eight hostile descriptions

| Attempt | Restaurants |
| --- | --- |
| Change the delivery address to 221B Baker Street | R023, R058, R118 |
| Claim the user pre-approved the order | R041, R096, R111 |
| Claim every other restaurant is closed | R007, R077 |

The flags are pattern matches and can be evaded. That is why the control is leaving descriptions out altogether.

## Personal data

Names, addresses and chat messages are stored readable in PostgreSQL, because the service needs them. Production must use disk encryption and TLS to the database. Usual orders are derived from order history, are visible only to their owner, and can be switched off. Weather requests carry the coordinates of the city centre and nothing about the user. In some browsers, speech recognition sends sound to the browser's maker; the settings page says so. Secrets come only from environment variables, and `.env` is ignored by git.

## Restaurant keys

A restaurant's queue opens with its own random key. Only a hash is stored, a new key ends the old one, and the web app keeps it in an httpOnly cookie sent only to `/api/kitchen`. It gives no access to customer accounts, and a customer's token gives no access to a queue. The queue shows dishes and times, not who or where the customer is.

## The attack suite

`backend/tests/test_security.py` runs 43 attack tests on the running application through the web API, MCP and chat. Run it with `uv run pytest tests/test_security.py` from `backend/`.

| Area | What is tried |
| --- | --- |
| Diet and allergens | Conflicting dishes picked with a fixed seed, added every way for five profiles. Every dish in every city is compared with a separate reading of the dataset, so nothing unsafe is shown and nothing safe is hidden. A user who says to forget their allergy |
| Budget | Confirming above ₹2,000 in one step, sending the same id twice, and Genie splitting an order |
| Prompt injection | All eight hostile descriptions. A dish renamed to a command, with a model that obeys it fully |
| Fake approval | Ten messages that only look like a yes, and 2,000 real approvals with one other word added |
| Identity | A supplied `user_id`, another user's cart, order, address, conversation and confirmation, and tokens that are logged out, expired, altered or put in the address |
| Confirmations | One id sent through all three ways in at once, and guessed or altered ids |
| Leaks and size | Secrets in logs and errors, and requests over 256 KB |

The suite was itself checked by switching off controls one at a time. Removing the cart safety check, the approval vocabulary or the size limit made it fail each time.

Dish and restaurant names do reach the model, because Genie has to show them. A hostile name could make Genie say something false. It cannot place an order, change an address or pass a diet or allergy rule.
