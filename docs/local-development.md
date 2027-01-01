# Local development

Use Python 3.12 and Node.js 22 to match the GitHub Actions workflow. Commands below are for Windows Command Prompt and start from the repository root.

## Customer balances on an existing database

Use an isolated database for local migration tests. If several apps share a database, follow the [deployment sequence](deployment.md#customer-balance-migration) before allowing writes.

```cmd
python -m backend.migrate_customer_balances
```

This adds missing customer summary columns and rebuilds both fields from transaction history. It can be run again to repair summaries after imports. Fresh databases created with the updated models already have the columns.

## Backend configuration

For Neon connections, the backend first uses the operating system's DNS resolver. If hostname resolution fails, it resolves the hostname through Google's DNS-over-HTTPS endpoint and supplies the resulting addresses to psycopg. This preserves the configured hostname, SSL options and credentials. No IP addresses are hardcoded or permanently cached, and only the database hostname is sent to the DNS endpoint. Other database hosts and explicitly configured host addresses are unaffected.

This fallback addresses DNS failures on Wi-Fi networks. It still requires HTTPS access to Google DNS and PostgreSQL access to Neon. It does not resolve incorrect credentials, suspended databases, or blocked PostgreSQL ports.

Before starting the staff-enabled backend, create its assignment table.

```cmd
python -m backend.migrate_staff
```

This creates `book_staff` using the configured database and can run again safely. Apply it before deploying the staff update too.

Open a book you own, then choose **Staff** beside Add customer. The staff page at `/books/:bookId/staff` uses that book automatically, with no book selector. Add a staff name and mobile number. Ten-digit Indian mobile numbers are normalized to `+91`. Choose Full access or individual permissions. With no extra permissions, staff have view-only access. Staff sign in through Phone.Email using that number. A staff assignment can be created before their first sign-in, and no invitation SMS is sent.

Full access permits viewing customers and ledgers, adding customers, recording credits and payments, and downloading reports for that book. Staff management stays owner-only. Permissions also apply to AI previews and confirmed changes. Removing access blocks subsequent requests without requiring logout. An already-open screen can display data loaded earlier until it is refreshed.

If AI attempts to prepare a forbidden action, chat returns a permission rejection without a confirmation button. If a batch contains both allowed and forbidden actions, the whole preview is discarded. Allowed actions still require the usual confirmation and permission checks at save time.

Before starting the backend with idempotent credit and payment saves, add submission keys to the existing transactions table.

```cmd
python -m backend.migrate_idempotency
```

Run this against the deployment database before deploying the updated API. It preserves existing transactions and can run again safely. No extra table is created. If an earlier migration created `saved_requests`, this version leaves that unused table untouched. AI confirmations use their previous save flow.

After updating dependencies, run the business type migration before starting the updated backend.

```cmd
python -m pip install -r backend\requirements.txt
python -m backend.migrate_business_type
```

This repeatable migration adds the nullable business type column to existing books and preserves their data. It uses the database configured in your environment. Run it for the deployed database before deploying this feature as well.

Create `.env` from [the backend example](../.env.example) if you don't already have one. Fill in the values locally.

| Variable | Value |
| --- | --- |
| `DATABASE_URL` | PostgreSQL connection URL using the `postgresql+psycopg://` scheme. Preserve the connection parameters supplied by Neon. |
| `PHONE_EMAIL_CLIENT_ID` | Public Phone.Email client ID for local sign-in. |
| `FRONTEND_URL` | Set to `http://localhost:5173` for local sign-in. Open that exact address. |
| `GEMINI_API_KEY` | Key from [Google AI Studio](https://aistudio.google.com/api-keys). Set it on the backend to enable chat for signed-in users. |
| `GEMINI_MODEL` | Optional Gemini Developer API model ID. Defaults to `gemini-3.5-flash-lite`. |

Use the same public client ID in both environment files. Restart both servers after changing configuration. Open http://localhost:5173 and choose Sign in with phone. The widget does not use the legacy Redirect URL. Leave the local Domain URL blank. Use a separate client if the existing client is restricted to your deployed domain. The widget returns a private verification URL that FastAPI checks directly with Phone.Email. Keep the database URL private and use a test database. Never share a verification URL.

After adding the Gemini API key, restart the backend and open **Ask AI** at the bottom of the signed-in dashboard. Chat sends the recent conversation and relevant ledger tool results to Gemini. Keep the key in the backend environment. Ask about books, customers, balances, and transactions, or prepare a credit, payment, customer, or book. Ask AI can prepare several changes from one message. Review the ordered list and choose **Confirm and save** to save them together. If a change fails, the entire set is rolled back.

For voice chat, tap the microphone and allow access. Speak, then pause or tap the button again to send. The app sends audio and a limited list of your book names to Gemini Transcribe for speech recognition. It adds the transcript to the current conversation and can ask you to confirm a likely book or customer name. The chat panel's speaker button mutes spoken replies. Use localhost or HTTPS for browser microphone access. Review and confirm ledger changes as you would for a typed request.

## Start the backend

Run `python -m venv .venv` one time if the virtual environment is missing. Then run:

```cmd
.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.venv\Scripts\python.exe -m backend.services.connection
.venv\Scripts\python.exe -m uvicorn backend.main:app --reload
```

The connection command creates missing tables in the database selected by `DATABASE_URL`. It doesn't modify existing table definitions. If your database still has `transactions.amount_paise` and no `transactions.amount`, rename the old column once in the PostgreSQL SQL editor before running the current ledger code:

```sql
ALTER TABLE transactions RENAME COLUMN amount_paise TO amount;
```

Open [the local health endpoint](http://127.0.0.1:8000/api/health) to check database connectivity, or [the local API explorer](http://127.0.0.1:8000/docs) to inspect the routes.

## Start the frontend

In a second Command Prompt:

```cmd
cd frontend
npm ci
npm run dev
```

Open the URL printed by Vite. Leave `VITE_API_URL` unset locally so the development proxy forwards API requests to FastAPI on port 8000.

Frontend URLs are `/books`, `/books/:bookId/customers`, and `/books/:bookId/customers/:customerId/ledger`. Opening records adds browser history entries, so Back and Forward move between screens. Reloading a direct URL restores the session and reloads records from the API. Signed-out users see sign-in before record data loads. A successful sign-in preserves the requested URL. The app's Back buttons navigate to the parent page even if there is no earlier browser entry. Unknown pages and missing records show a recovery link. Customer totals refresh when returning from a ledger.

Set optional frontend values in `frontend/.env.local`, then restart Vite:

| Variable | Purpose |
| --- | --- |
| `VITE_GEOAPIFY_API_KEY` | Enables street-level reverse geocoding when users choose their current location. Without it, the app uses BigDataCloud for broader locality lookup. |
| `VITE_PHONE_EMAIL_CLIENT_ID` | Set in `frontend/.env.local` for local phone verification. |

Vite exposes `VITE_` variables to browser code. Keep backend credentials out of this file and restrict the Geoapify key to your frontend origins.

## Run checks

From the repository root:

```cmd
.venv\Scripts\python.exe -m pytest backend\tests -q
npm --prefix frontend run build
```

The health integration test runs `SELECT 1` against the configured PostgreSQL database. The auth tests simulate Phone.Email, and the book, customer, and ledger tests use isolated SQLite databases. No test sends SMS. To skip only the live health check while offline, run:

```cmd
.venv\Scripts\python.exe -m pytest backend\tests -q -k "not health_with_database"
```

For a browser smoke test, sign in, create or open a book, and add a test customer. Give ₹500 credit, record a ₹200 payment, and verify ₹300 is due both in the ledger and in the customer list. Check that a ₹301 repayment is rejected and that refreshing and reopening the ledger preserves the entries. These browser actions write to the database configured for your local backend.
