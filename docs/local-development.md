# Local development

Use Python 3.12 and Node.js 22 to match the GitHub Actions workflow. Commands below are for Windows Command Prompt and start from the repository root.

## Backend configuration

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
| `TWILIO_ACCOUNT_SID` | The Twilio account SID beginning with `AC`. |
| `TWILIO_AUTH_TOKEN` | The account Auth Token. |
| `TWILIO_VERIFY_SERVICE_SID` | The Verify service SID beginning with `VA`. |
| `FRONTEND_URL` | Optional allowed browser origin. Leave blank for Vite's local API proxy. |
| `GEMINI_API_KEY` | Key from [Google AI Studio](https://aistudio.google.com/api-keys). Set it on the backend to enable chat for signed-in users. |
| `GEMINI_MODEL` | Optional Gemini Developer API model ID. Defaults to `gemini-3.5-flash-lite`. |

The Twilio settings are required for real SMS sign-in. With a trial account, use a trial-verified recipient. Keep the database URL and Auth Token private.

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

Set optional frontend values in `frontend/.env.local`, then restart Vite:

| Variable | Purpose |
| --- | --- |
| `VITE_GEOAPIFY_API_KEY` | Enables street-level reverse geocoding when users choose their current location. Without it, the app uses BigDataCloud for broader locality lookup. |
| `VITE_LOCAL_TEST_PHONE` | Prefills the local development sign-in form. Use a trial-verified number when testing Twilio. |

Vite exposes `VITE_` variables to browser code. Keep backend credentials out of this file and restrict the Geoapify key to your frontend origins.

## Run checks

From the repository root:

```cmd
.venv\Scripts\python.exe -m pytest backend\tests -q
npm --prefix frontend run build
```

The health integration test runs `SELECT 1` against the configured PostgreSQL database. The auth tests simulate Twilio, and the book, customer, and ledger tests use isolated SQLite databases. No test sends SMS. To skip only the live health check while offline, run:

```cmd
.venv\Scripts\python.exe -m pytest backend\tests -q -k "not health_with_database"
```

For a browser smoke test, sign in, create or open a book, and add a test customer. Give ₹500 credit, record a ₹200 payment, and verify ₹300 is due both in the ledger and in the customer list. Check that a ₹301 repayment is rejected and that refreshing and reopening the ledger preserves the entries. These browser actions write to the database configured for your local backend.
