# Smart Credit Ledger

Smart Credit Ledger is a web app for managing customer credit across one or more business books. A merchant signs in through Phone.Email, opens a book, adds or searches for customers, and records credit or payments in each customer's ledger.

## Guides

| Guide | What it covers |
| --- | --- |
| [Local development](local-development.md) | Environment variables, database setup, starting the app, and testing |
| [CI and deployment](deployment.md) | GitHub checks, Render configuration, and release verification |
| [HTTP API contract](../contracts/api.md) | Routes, authentication, input and output, and errors |
| [Database and ledger rules](../contracts/data.md) | Tables, ownership, paise amounts, and balance calculations |

## How the app fits together

| Area | Implementation |
| --- | --- |
| Frontend | React and Vite in [frontend/](../frontend/) |
| API | FastAPI routes in [backend/](../backend/) |
| Data | SQLAlchemy table definitions in [database/](../database/) and PostgreSQL on Neon |
| Sign-in | Phone.Email (production token exchange or local widget), with bearer sessions stored in PostgreSQL |
| Address lookup | Browser geolocation with Geoapify, or BigDataCloud for locality lookup when Geoapify is unconfigured |

The current app supports book creation and switching, optional business addresses, and customer ledgers. The customer list shows due amounts and supports search, balance filters, and sorting by name, amount, or transaction date.

Use **Download PDF** in a customer ledger to save the complete statement with totals and running balances.

Use **Download PDF** on the customer list page to export all customers in the current book, including their phone numbers, outstanding amounts and total due. This exports the entire book regardless of current search or filters. Staff need Download reports permission.

Owners can manage staff per book through the Staff tab, with Full access or individual customer, credit, payment and report permissions. Staff sign in using Phone.Email. The same permissions apply to AI changes. WhatsApp and SMS reminder links open the user's messaging app with a prepared message.

Customer editing, archiving, deletion, automatic reminder delivery, transaction reversals, and a Settings tab are outside the current implementation.
