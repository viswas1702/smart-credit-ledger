# Database and ledger rules

SQLAlchemy definitions live in [database/](../database/). PostgreSQL is the runtime database. The tests for books, customers, and the ledger use isolated SQLite databases.

| Table | Columns | Relationship or rule |
| --- | --- | --- |
| `auth_users` | `phone`, `created_at` | The verified phone is the primary key. |
| `auth_sessions` | `token_hash`, `phone`, `expires_at` | Each session belongs to an auth user. Only the SHA-256 hash of the bearer token is stored. |
| `books` | `id`, `owner_phone`, `business_name`, `location`, `business_type` | An owner can have multiple books. Address and business type are optional. Business type is a nullable string up to 32 characters, validated by the API. |
| `book_staff` | `book_id`, `phone`, `name`, `add_customers`, `credit`, `payment`, `download_report` | Composite primary key prevents duplicate assignments. Each assignment belongs to one book. Phone is matched to verified sign-in and need not reference an existing user. All additional permissions default to false. |
| `customers` | `id`, `book_id`, `name`, `phone`, `balance_paise`, `last_transaction_at` | Each customer belongs to one book. The summary starts at zero paise and a null timestamp. |
| `transactions` | `id`, `customer_id`, `type`, `amount`, `created_at`, `idempotency_key` | Each entry belongs to one customer. `type` is `credit` or `payment`, and `amount` is positive whole paise. Nullable submission keys are unique per customer and protect manual credit and payment saves. |

The access path is **signed-in user → owned or assigned book → customer → transactions**. The API checks ownership or staff assignment, the requested action's permission, and customer membership. Transaction records inherit their book through the customer. There is no separate book ID on an entry. Only owners may grant, edit or remove staff access.

## Balance rules

- Customer balances are derived from transaction rows. Total credit minus total payments gives the amount due. A customer with no entries has zero due.
- The customer list and its PDF read the stored balance and latest entry timestamp directly from customers. Manual and confirmed AI entries update these fields in the same database transaction as the entry. The timestamp is the maximum entry creation time.
- The ledger walks entries in ascending ID order to calculate running balances, then returns them newest first.
- The PostgreSQL write transaction locks the customer row before checking the amount owed and writing the entry. A repayment greater than the current amount owed is rejected.
- Replaying an identical manual submission with the same customer and idempotency key returns the ledger without changing the summary. There is no reversal, edit, or delete route for transactions.

## Location and phone verification

The browser can send a one-time location reading to Geoapify, or BigDataCloud if a Geoapify key is absent, to resolve a readable address. Only the address text is saved to a book. Phone.Email handles verification. PostgreSQL stores users and sessions without verification codes or verification URLs.

See [local setup](../docs/local-development.md) for creating tables and handling an older transaction column name.
