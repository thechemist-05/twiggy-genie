# Security

Rules live in the backend services, with the database as a second line. The prompt is not a control.

| Threat | Control | State |
| --- | --- | --- |
| Order without approval, or a replayed confirmation | Foreign key, NOT NULL and UNIQUE on `orders.confirmation_id` | Built, tested |
| Cross-user cart, address or confirmation at order time | Composite foreign keys with `user_id` | Built, tested |
| Missing allergen data read as safe | `dishes.allergens_known`; unlabelled allergens are kept and marked unverifiable | Data built, enforcement in Phase 2 |
| Instructions hidden in restaurant descriptions | Kept out of prompts and MCP results. Import also flags them, currently 8 of 120 | Flags built, exclusion in Phases 2 to 4 |
| Stolen database reveals logins | Argon2id password hashes. Tokens are 256-bit random values stored as SHA-256 digests | Columns built, logic in Phase 2 |
| Agent places an order on a vague message | `place_order` is withheld from the model until the user approves the latest preview | Phase 4 |
| Cart changed after preview | Confirmation bound to cart version, contents, address and total | Columns built, logic in Phase 2 |
| Simultaneous `place_order` calls | Row lock in one transaction, plus the unique key | Key built, lock in Phase 2 |
| Abuse of the public token endpoint | Rate limit, short expiry | Phase 2 |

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
