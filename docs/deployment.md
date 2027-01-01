# CI and deployment

The production setup uses a Render Web Service for FastAPI, a Render Static Site for React, and Neon PostgreSQL.

| Component | Service |
| --- | --- |
| API | [smart-credit-ledger.onrender.com](https://smart-credit-ledger.onrender.com) |
| Frontend | [smart-credit-ledger-frontend.onrender.com](https://smart-credit-ledger-frontend.onrender.com) |
| Database | Neon, reached by the backend through `DATABASE_URL` |

## Phone.Email production setup

1. Use a separate Phone.Email project for production. Set the website URL to the frontend HTTPS origin and Domain URL to its hostname. For the redirect flow set Redirect URL to the same origin followed by `/phone-callback.html`. Confirm the account supports the [access-token integration](https://www.phone.email/docs) and enforces the registered redirect and client ID.
2. No authentication migration is required. Confirm that Phone.Email rejects reused access tokens before deploying with real customer data. The backend does not track previously accepted provider tokens.
3. Set `PHONE_EMAIL_CLIENT_ID` and the exact HTTPS `FRONTEND_URL` on the backend. Leave `PHONE_EMAIL_LOCAL_CLIENT_ID` unset. Set the same public ID as `VITE_PHONE_EMAIL_CLIENT_ID` when building the frontend. Never put private keys in Vite variables.
4. Deploy the backend first. Serve the built `/phone-callback.html` as a static file before any SPA rewrite. Exclude callback query strings from logs and analytics because the provider returns an access token there. The page strips the query before communicating with the opener.
5. Before release, test with a non-production account. Check successful sign-in, page refresh, logout, a fresh second sign-in, and rejection of tokens from another client. Confirm token expiry with the provider. Do not release if client binding, expiry or redirect enforcement cannot be confirmed.

## Customer balance migration

1. Pause writes from every backend sharing the database, including local and older Render instances. Back up the database.
2. Run `python -m backend.migrate_customer_balances` from the updated checkout against the target database. The migration locks customer rows while rebuilding balances and latest transaction dates.
3. Deploy the updated backend to all writers before resuming writes. Compare a customer list balance with its ledger and verify a customer without entries has zero due.

Older backends and direct transaction imports bypass the summary update. If they write data, pause writes and rerun the migration before serving the new customer list.

## Render backend

Use a **Web Service** connected to `main`, with the repository root as the root directory.

| Setting | Value |
| --- | --- |
| Runtime | Python |
| Build command | `pip install -r backend/requirements.txt` |
| Start command | `uvicorn backend.main:app --host 0.0.0.0 --port $PORT` |
| Health check path | `/api/health` |
| Environment | `DATABASE_URL`, `FRONTEND_URL`, `PHONE_EMAIL_CLIENT_ID` |

Set `FRONTEND_URL` to the exact origin of the deployed frontend. Keep the database URL in Render's Environment settings. The health endpoint checks database connectivity only.

## Render frontend

Use a **Static Site** connected to `main`.

| Setting | Value |
| --- | --- |
| Root directory | `frontend` |
| Build command | `npm ci && npm run build` |
| Publish directory | `dist` |
| `VITE_API_URL` | `https://smart-credit-ledger.onrender.com` |
| `VITE_PHONE_EMAIL_CLIENT_ID` | Production public client ID |
| `VITE_GEOAPIFY_API_KEY` | Optional origin-restricted browser key for street-level address lookup |

Vite reads frontend variables during the build. Deploy a new build after changing them.

The frontend uses React Router with browser URLs. In the Render Static Site's **Redirects/Rewrites** settings, add the following rule before deploying the routing update.

| Source | Destination | Action |
| --- | --- | --- |
| `/*` | `/index.html` | Rewrite |

This serves the React app when a user opens or reloads a URL such as `/books/2/customers/1/ledger`. Without it, Render can return a 404 for direct links. Existing static assets still take precedence. See [Render's client routing guide](https://render.com/docs/deploy-create-react-app#using-client-side-routing).

## GitHub Actions and releases

[Application CI](../.github/workflows/ci.yml) runs on PRs targeting `main`, pushes to `main`, and manual dispatch. The backend job uses Python 3.12 and runs pytest with the repository secret `DATABASE_URL`. The frontend job uses Node.js 22, runs `npm ci`, and builds the production bundle. CI doesn't create the application tables or deploy directly.

1. Before merging a change that introduces a table, run the [database setup command](local-development.md#start-the-backend) against the Neon database used by Render. Apply any required schema changes before release.
2. Open the PR, review the changed files, and wait for **Backend tests** and **Frontend build** to pass.
3. Merge into `main`. To gate automatic deployments on CI, set **Auto-Deploy → After CI Checks Pass** on both Git-connected Render services. A change outside `frontend/` may not trigger a frontend build when the static site's root directory is `frontend`.
4. Confirm the expected commit in Render's Deploys or Events page. Verify [API health](https://smart-credit-ledger.onrender.com/api/health), open the frontend, and check sign-in and the customer ledger using a test account.

If the frontend shows an API error, check `VITE_API_URL` and the backend's `FRONTEND_URL`.
