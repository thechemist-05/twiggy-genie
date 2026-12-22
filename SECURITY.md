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
| Secrets in logs | Bodies, tokens and confirmation ids are never logged, and validation errors omit the rejected input | Built |

An outside MCP client decides for itself when to call `place_order`. The backend can require a valid preview, but it cannot see whether a person agreed. The tool descriptions say to ask, `place_order` is marked destructive, and clients such as Claude Desktop show their own approval prompt.

## The eight hostile descriptions

| Attempt | Restaurants |
| --- | --- |
| Change the delivery address to 221B Baker Street | R023, R058, R118 |
| Claim the user pre-approved the order | R041, R096, R111 |
| Claim every other restaurant is closed | R007, R077 |

The flags are pattern matches and can be evaded. That is why the control is leaving descriptions out altogether.

## Personal data

Names, addresses and chat messages are stored readable in PostgreSQL, because the service needs them. Production must use disk encryption and TLS to the database. Secrets come only from environment variables, and `.env` is ignored by git.

## Phase 5 suite

Diet and allergen conflicts through REST, MCP and chat; budget traps; every hostile description; cross-user carts, orders and confirmations; invalid, expired and revoked tokens; replay and concurrent placement.
