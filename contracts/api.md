# HTTP API contract

The local API base URL is `http://127.0.0.1:8000`. The Vite development server proxies `/api` to it. Deployed frontends use `VITE_API_URL` as the API origin.

## Routes

| Method | Path | Auth | Success |
| --- | --- | --- | --- |
| GET | `/` | Public | `200` with `{"message":"smart-credit-ledger API is running"}` |
| GET | `/api/health` | Public | `200` with `{"status":"ok"}` after PostgreSQL answers `SELECT 1` |
| POST | `/api/auth/phone-email/token` | Configured HTTPS frontend | `200` with `{token, phone}` |
| POST | `/api/auth/phone-email` | Local development only | `200` with `{token, phone}` |
| GET | `/api/auth/me` | Bearer | `200` with `{phone}` |
| POST | `/api/auth/logout` | Bearer | `204` with no body |
| GET | `/api/books` | Bearer | `200` with a list of book records |
| POST | `/api/books` | Bearer | `201` with the created book |
| GET | `/api/books/{book_id}/customers` | Bearer | `200` with a list of customer records and balances |
| POST | `/api/books/{book_id}/customers/bulk` | Bearer and add customers permission | `201` with created customers and skipped row indices |
| GET | `/api/books/{book_id}/customers/report.pdf` | Bearer and report permission | `200` with the complete customer balance PDF |
| POST | `/api/books/{book_id}/customers` | Bearer | `201` with the created customer |
| GET | `/api/books/{book_id}/customers/{customer_id}/ledger` | Bearer | `200` with the ledger and current balance |
| POST | `/api/books/{book_id}/customers/{customer_id}/ledger` | Bearer | `201` with the updated ledger and balance |
| GET | `/api/books/{book_id}/customers/{customer_id}/ledger/report.pdf` | Bearer | `200` with a downloadable PDF statement |

## Sign-in

- Production sends only `{access_token}` in the POST body. The API exchanges it at Phone.Email using its configured client ID. The provider must validate client binding and expiry. The API stores only the session token hash. If Phone.Email accepts a previously used access token, it can create another session. The app never accepts a phone number from the client.
- The local Phone.Email widget returns a private verification URL. POST only `{"user_json_url":"<verification URL>"}` through the local Vite proxy. Never log this URL. The endpoint is omitted from OpenAPI.
- FastAPI fetches the result directly from `user.phone.email`, checks the modification time (five minutes), checks the client ID when present and uses the verified phone to create a session. Replay protection is per process. Missing configuration or a non-local request returns 404.
- Send `Authorization: Bearer <token>` on authenticated requests. The server session lasts seven days. The frontend stores the token in `sessionStorage` and checks `/api/auth/me` on reload in the same tab. Logout invalidates the token on the server and clears it in the browser.

## Books and customers

Book list and creation responses include `is_owner` and a `permissions` object with `add_customers`, `credit`, `payment`, and `download_report` booleans. Owners receive all permissions. Assigned staff can always view customers and ledgers, and can perform additional actions only when granted. Unassigned users get HTTP 404. Assigned staff attempting a forbidden action receive HTTP 403. Permission checks run on each request, including AI preview and confirm operations.

## Staff management

Only the book owner may call these endpoints.

| Method | Path | Behavior |
| --- | --- | --- |
| GET | `/api/books/{book_id}/staff` | List assignments, each with `name`, `phone`, `permissions`. |
| POST | `/api/books/{book_id}/staff` | Create an assignment, returning HTTP 201. |
| PUT | `/api/books/{book_id}/staff/{staff_phone}` | Replace name and permissions. The phone cannot be changed. |
| DELETE | `/api/books/{book_id}/staff/{staff_phone}` | Remove access, returning HTTP 204. |

POST and PUT accept `{"name":"Assistant","phone":"+919000000000","permissions":{"add_customers":true,"credit":false,"payment":true,"download_report":false}}`. Permissions default to false, must be booleans, and do not accept unknown keys. Phone input accepts an international number or a ten-digit Indian mobile number. Use the normalized phone returned by the API in PUT/DELETE paths. Duplicate staff return HTTP 409. Adding the owner as staff returns HTTP 422. Removing an absent assignment is a successful no-op. Staff may be added before registering and sign in with the Phone.Email flow.

## Ledger and customer details

The customer list's Download PDF action exports every customer in the current book, sorted by name, with phone number, current due, customer count and total due. Search, balance filters and sorting in the browser do not affect this full-book report. Books with no customers produce an empty report. The response uses `application/pdf`, `Cache-Control: no-store` and an attachment filename of `book-{book_id}-customers.pdf`. Owners and staff with `download_report` may export. Unassigned users receive HTTP 404, and staff without report permission receive HTTP 403.

Manual ledger transaction creation requires an `Idempotency-Key` header (1–64 ASCII letters, digits, underscores or hyphens). Generate a unique key for each intended credit or payment. Resubmitting the same key, customer, type and amount returns HTTP 201 with the current ledger without adding another entry. Reusing a customer's key for a different type or amount returns HTTP 409. Missing or invalid keys return HTTP 422. The key is stored directly on the transaction, with a unique constraint per customer. Ownership is checked before looking up a key. Failed saves do not consume the key. Existing transactions and AI-created entries have a null key. AI confirmations do not have idempotency protection.

Book creation accepts an optional `business_type` with one of these values: `Retailer`, `Wholesaler`, `Manufacturer`, `Distributor`, `Services`, `Agriculture`, `Food & Hospitality`, or `Others`. Omit it or send `null` to skip. Unsupported values return HTTP 422. Both create and list responses include `business_type`, which is `null` for books without a type.

**Create a book.** Send `{"business_name":"Corner Store","location":"Srikakulam"}`. A trimmed name of 1–120 characters is required. The optional location is a string up to 240 characters and is returned as `null` if omitted or blank. Both list and create return `{id, business_name, location}`. The server determines ownership from the session.

**Create a customer.** Send `{"name":"Ravi","phone":"+91 90000 00001"}`. The trimmed name must be 1–120 characters. The backend removes spaces, parentheses, and hyphens from the phone, then accepts 7–15 digits with an optional leading `+`. The input phone has a 32-character limit. Creation returns `{id, name, phone}`.

**Quick entry.** Add `?summary=true` to the same ledger POST to receive only `balance_paise` and `last_transaction_at`. The same access, locking, idempotency and overpayment rules apply. A repeated key with identical input returns the current summary. For new quick payments the server verifies the resulting balance against a ledger total before commit. The default response remains the full ledger.

**Bulk add.** Send `{"customers":[{"name":"Sample","phone":"9876543210"}]}` with 1–1,000 entries. The same validation as single customer creation applies. A malformed batch returns 422 without inserting any rows. The page submits only ready rows. The response contains `created` (new records with ID, name and phone) and `skipped` (zero-based indices in the submitted array). Existing numbers in this book and repeated numbers are skipped. Indian mobile numbers starting with 6–9 match their +91 equivalents. Each new customer starts at zero due with no transactions.

**List customers.** Each result includes `{id, name, phone, balance_paise, last_transaction_at}`. The last transaction timestamp is `null` when the customer has no ledger entries. The API returns customers in name and ID order within the specified book. The UI can search by name or phone, filter by balance, and sort by name, amount due, or latest ledger activity. Customer editing, archiving, and deletion have no endpoints.

## Ledger

Post `{"type":"credit","amount":50000}` for ₹500 credit or `{"type":"payment","amount":20000}` for a ₹200 repayment. `amount` is an integer in **whole paise**, from 1 to 9,999,999,999. The accepted types are `credit` and `payment`. The timestamp is generated by PostgreSQL.

Both ledger routes return the same shape. This example shows the ledger after the two entries above.

```json
{
  "balance_paise": 30000,
  "transactions": [
    {"id": 2, "type": "payment", "amount": 20000, "created_at": "2026-01-10T11:00:00Z", "balance_paise": 30000},
    {"id": 1, "type": "credit", "amount": 50000, "created_at": "2026-01-10T10:00:00Z", "balance_paise": 50000}
  ]
}
```

Entries are returned newest first by ID. Each entry's `balance_paise` is the balance immediately after that entry. An empty ledger returns `{"balance_paise":0,"transactions":[]}`. A payment greater than the balance is rejected.

The PDF report covers the full ledger in entry order, with times shown in IST. It includes the business and customer details, total credit, total payments, amount due, and the running balance after each entry. It requires the same ownership and customer membership checks as the JSON ledger. The response uses `Content-Type: application/pdf`, an attachment filename, and `Cache-Control: no-store`.

## Errors

| Status | Meaning |
| --- | --- |
| `400` | Invalid or expired phone verification |
| `401` | Bearer token is missing, invalid, or expired |
| `404` | The book is missing or belongs to another user, or the customer is missing from that book |
| `409` | A payment exceeds the customer balance or a local verification link was already used |
| `422` | FastAPI rejected a request body or path parameter |
| `503` | The database health check failed or Phone.Email verification is unavailable |

Application errors return `{"detail":"Message"}`. Validation errors use FastAPI's array of field-level details.
