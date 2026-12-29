# Smart Credit Ledger

Smart Credit Ledger is a web app for managing customer credit across one or more business books. A merchant signs in by SMS, opens a book, adds or searches for customers, and records credit or payments in each customer's ledger.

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
| Sign-in | Twilio Verify for SMS, with bearer sessions stored in PostgreSQL |
| Address lookup | Browser geolocation with Geoapify, or BigDataCloud for locality lookup when Geoapify is unconfigured |

The current app supports book creation and switching, customer creation and search, due amounts, and customer ledgers. Location is optional. Customer edit, archive, and delete, staff access, reports, payment reminders, and transaction reversals are outside the current implementation.
