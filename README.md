# StevesAI Project

## Overview

This project is a FastAPI-based application with multiple feature modules. Each folder under the root implements a separate application or service, and `app.py` combines them into one FastAPI server.

The project supports:
- user authorization via a whitelist and OTP
- admin authorization via a dedicated admin login
- multiple sub-applications exposed as routers
- SQLite or MySQL database via SQLAlchemy
- static pages for the main entry and admin/editor panels

## Main entry file: `app.py`

This file creates the FastAPI app and includes all routers.

Key points:
- `FastAPI(title="LxIntel")` creates the application.
- Static files are mounted for `casevalue` at `/casevalue/static`.
- The root path `/` serves `static/index.html`.
- Admin login is available at `/admin/login`.
- Editor login page is available at `/editorpanel`.
- The app includes routers with prefixes, for example:
  - `/casevalue`
  - `/VICP-Attorney-Fees`
  - `/Settlement_Predictor`
  - `/Injury_Intelligence`
  - `/Vehicle_loss_Analyzer`
  - `/Playbook_chatbot`
  - `/vicp_prediction`
  - `/FAA_MedCert_Case_Builder`
  - `/intakeops`
- Custom exception handlers are registered for HTTP, validation, and unhandled errors.
- CORS middleware is enabled for all origins.

## Database and models: `db.py`

This file configures SQLAlchemy and defines the main database models.

### Database configuration
- Loads `DATABASE_URL` from `.env`.
- If the URL starts with `sqlite`, SQLite is used.
- Otherwise it uses SQLAlchemy with SSL settings for remote MySQL.
- `SessionLocal` is the session factory.
- `Base` is the SQLAlchemy declarative base.
- At import time, `Base.metadata.create_all(bind=engine)` creates tables automatically.

### Important models
- `Whitelist`: stores authorized user emails, roles, and optional password hashes.
- `OTPVerification`: stores temporary OTP codes for email verification.
- `ActiveSession`: stores session metadata.
- `PromptLog`: logs prompts, token usage, and cost data.
- `ApiErrorLog`: stores API error records.
- `Template`: stores reusable templates.

Additional models exist for the various subprojects, including jury study data, lead intake, email logs, ledger data, and other domain-specific records.

### Database access helper
- `get_db()`: yields a DB session and closes it automatically.

## Authorization flows

### Admin authorization
Implemented in `admin/auth.py`.

- `ADMIN_EMAIL` and `ADMIN_PASSWORD` are loaded from `.env`.
- `verify_admin_credentials(email, password)` checks the credentials.
- `create_admin_token()` returns a JWT token valid for 24 hours.
- `get_current_admin(token)` extracts the `role` from the JWT and only allows admin users.

### Admin router: `admin/router.py`

This router is protected by `get_current_admin` for all endpoints.

Endpoints:
- `GET /admin/whitelist`: list all authorized users in the DB whitelist.
- `POST /admin/whitelist`: add a new authorized user.
- `DELETE /admin/whitelist`: remove an authorized user.

This router uses the `Whitelist` DB model, so admin authorization is stored in the database.

### User authorization and OTP: `auth_utils.py`

This is the shared auth utility layer used by many routers.

Core functions:
- `is_authorized(email)`: checks if the email exists in the DB whitelist.
- `send_otp(email)`: sends an OTP email if the email is authorized.
- `verify_otp(email, otp)`: checks the submitted OTP and deletes the record.
- `create_password(email, password)`: sets a password for a whitelist user.
- `reset_password(email, otp, new_password)`: verifies OTP and updates the password.

OTP workflow:
- A user requests OTP (`send_otp`).
- The system sends an email through Microsoft Graph using `msal` and `httpx`.
- The OTP is stored in `OTPVerification` for 10 minutes.
- The user submits OTP (`verify_otp`).
- If valid and not expired, the record is deleted.

### `VerdictIQ` whitelist file

`VerdictIQ` has an additional local whitelist source:
- `VerdictIQ/utils.py` loads `whitelist.txt`.
- `is_authorized(email)` in that module checks that local file.

So:
- `VerdictIQ` uses `whitelist.txt` for its own UI authorization.
- Most other modules use the DB `Whitelist` table.

## Folder-by-folder summary

### `admin/`
Contains admin-only routes and authentication.
- `auth.py`: admin JWT login / verification.
- `router.py`: admin CRUD for the whitelist.

### `casevalue/`
A feature module with its own router and utilities.
- `router.py`: case value endpoints.
- likely handles document ingestion, evaluation, and data processing.

### `VerdictIQ/`
A jury study analysis module.
- `router.py`: endpoints for uploading and processing verdict data.
- `utils.py`: data transformation, validation, study ingestion, and authorization.
- stores specific jury-study models in `db.py`.

### `FAA_MedCert_Case_Builder/`
A module for FAA medical certificate case building.
- `router.py`: API endpoints.
- `services/`: ingestion, embedding, indexing, search.
- `shared/`: common config and Azure/OpenAI wrappers.

### `Injury_Intelligence/`
A module that likely analyzes injury cases.
- `router.py`: endpoints for the injury intelligence feature.
- `templates/`: UI templates for the feature.

### `MVA_Platform/`
A module for motor vehicle accident lead intake.
- `router.py`: lead intake and referral endpoints.
- `outlook_utils.py`: Microsoft Graph mail integration.
- templates for UI.

### `Playbook_chatbot/`
A chatbot module with RAG and tutorial flows.
- `router.py`: endpoints for chat UI, onboarding, editor access.
- `chat_service/`: chatbot logic, retrieval, NAFI tutorial.
- `ingestion_service/`: document ingestion, chunking, embeddings.
- `shared/`: config and OpenAI/Azure wrappers.

### `Settlement_Predictor/`
A settlement estimation module.
- `router.py`: endpoints for predicting settlement values.

### `Vehicle_loss_Analyzer/`
A vehicle loss analysis module.
- `router.py`: endpoints for vehicle loss workflows.

### `VICP_Attorney_Fees/`
A fee calculator module.
- `router.py`: endpoints and file handling.
- `utils/`: ledger pipeline, lead generation, Excel parsing.

### `VICP_Prediction/`
A prediction module.
- `router.py`: endpoints for case prediction.
- `utils.py`: prediction helpers.

### Root files
- `app.py`: main server and router registration.
- `db.py`: SQLAlchemy models and DB configuration.
- `auth_utils.py`: shared auth functions.
- `error_tracker.py`: global exception handlers.
- `session_redis.py`: Redis session helper.
- `requirements.txt`: Python dependencies.
- `static/`: root static pages.

## Key file relationships

### How routers are wired
`app.py` imports each router and mounts it under a prefix.
For example:
- `casevalue.router` becomes `/casevalue`
- `Playbook_chatbot.router` becomes `/Playbook_chatbot`
- `FAA_MedCert_Case_Builder.router` becomes `/FAA_MedCert_Case_Builder`

### How auth is shared
Most routers import from `auth_utils.py`:
- `authenticate_user`
- `create_access_token`
- `get_current_user`
- `is_authorized`
- `reset_password`
- `send_otp`
- `verify_otp`

This means the user login flow is centralized.

### How database sessions work
- Routers call `get_db()` from `db.py` or manually use `SessionLocal()`.
- `get_db()` yields a session in dependency injection.
- `auth_utils.py` also uses `SessionLocal()` directly for OTP operations.

## How admin authorization works

### Setup
1. Put `ADMIN_EMAIL` and `ADMIN_PASSWORD` in `.env`.
2. Start the server.

### Login
- The form POSTs to `/admin/login`.
- `admin/auth.py` verifies the credentials.
- If valid, it returns a JWT access token.

### Protected admin routes
- `admin/router.py` is protected with `Depends(get_current_admin)`.
- Only valid admin tokens can access these endpoints.

### Admin actions
- Add authorized emails to the DB whitelist.
- View all authorized emails.
- Remove emails from the whitelist.

## How to run this project

### 1. Install dependencies
```bash
pip install -r requirements.txt
```

### 2. Set environment variables
Create a `.env` file with at least:
```env
DATABASE_URL=sqlite:///stevesai.db
ADMIN_EMAIL=your-admin@example.com
ADMIN_PASSWORD=your-password
ACCESS_TOKEN_EXPIRE_MINUTES=43200
```

Additional env values are used for Microsoft Graph and OpenAI/Azure features:
- `Tenant_ID`
- `Application_ID`
- `Secret_Value`
- `MAILBOX_USER`
- `OPENAI_API_KEY`
- `AZURE_*` keys for Azure services
- `VICP_assistant_id`, `SETTLEMENT_assistant_id`, `VEHICLE_LOSS_ANALYZER_PROMPT_ID`, etc.

### 3. Start the server
```bash
uvicorn app:app --reload
```

### 4. Visit the app
- Main app: `http://127.0.0.1:8000/`
- Admin panel: `http://127.0.0.1:8000/adminpanel`
- Editor panel: `http://127.0.0.1:8000/editorpanel`

## How to add a verified/login email

### For most features
Add the email in the DB `whitelist` table.
This is the actual authorization list used by most routers.

### For `VerdictIQ`
Add the email to `whitelist.txt` in the project root.
`VerdictIQ/utils.py` reads that file for its own authorization.

## Troubleshooting

### Common issues
- Missing env variables -> app fails on startup or feature routes.
- Missing packages like `msal`, `azure`, `pdfplumber`, or `redis`.
- `db.py` must be able to connect to the configured `DATABASE_URL`.

### Validation helper
A `validate_imports.py` script exists in the root to check module imports and basic router health.
Run:
```bash
python validate_imports.py
```

## How to understand the project better

### Start from `app.py`
This is the easiest place to begin, because it shows all active modules and their URL prefixes.

### Then inspect `db.py`
This shows the application data model and how database sessions are created.

### Then read `auth_utils.py`
This is the shared login/OTP/auth layer used by most modules.

### Finally inspect each folder router
Each folder has a `router.py` that defines endpoints and imports feature-specific helpers.

## Recommended learning path
1. `app.py` for server structure
2. `admin/auth.py` for admin JWT login
3. `auth_utils.py` for user auth/whitelist/OTP
4. `db.py` for persistence
5. `admin/router.py` for whitelist management
6. One feature folder at a time: `VerdictIQ`, `casevalue`, `Playbook_chatbot`, etc.

## Notes
- Several routers are currently commented out in `app.py` (`Demand_optimizer`, `Email2AI`, `bookbuilder`). These are not active unless uncommented.
- `session_redis.py` provides Redis session storage, but the project uses it only where session-backed features exist.
- `error_tracker.py` centralizes exception handling for nicer API error responses.

---

This README is designed to make the entire repository easier to understand. If you want, I can also generate a second document that walks through one full login flow end-to-end with exact URL paths and function calls.