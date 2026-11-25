# AI OSM Platform

Prototype sign-in and evaluator-invitation flow for the AI-assisted on-screen marking platform. The FastAPI package lives under `backend/ai_osm_platform`; the React application lives under `frontend/`.

## Backend layout

```text
backend/ai_osm_platform/
├── api/
│   ├── api_router.py
│   ├── dependencies.py
│   └── endpoints/v1/
├── core/
├── db/
├── schemas/
├── services/
├── cli.py
└── main.py
```

`main.py` creates the FastAPI application and connects the aggregated API router. Version-one endpoint modules are grouped under `api/endpoints/v1/`. On startup, the prototype initializes tables and applies the small `is_active` column migration needed by existing SQLite databases.

Administrators can configure one organization name, create subjects with editable variants (A–D by default), invite evaluators, and assign the same subject variant to multiple evaluators. Removing an evaluator deactivates the account rather than deleting it; existing assignment records remain. Evaluators see a placeholder overview and a read-only list of their assignments.

## What is included

- Admin account bootstrapped as `admin@gmail.com` with the prototype password `admin123`.
- Admin-only evaluator invitations, shown once as a one-time setup code.
- Evaluator password activation and later sign-in.
- A single organization profile, configurable subjects and variants, and evaluator-to-variant assignments.
- Evaluator deactivation that prevents sign-in while preserving assignments and history.
- Password hashes stored with bcrypt and API access tokens signed as JWTs.
- SQLAlchemy persistence with SQLite by default and PostgreSQL support through a database URL. Evaluator paper assignments and role-specific marking tabs are not included yet.

## Run locally

Copy `.env_example` to `.env` in the project root, then set `AI_OSM_JWT_SECRET` to a generated random value. The prototype admin account is bootstrapped from the `AI_OSM_ADMIN_EMAIL` and `AI_OSM_ADMIN_PASSWORD` environment variables; the password is bcrypt-hashed before it is stored. Never commit `.env`; it is ignored by git.

From the project root, install the Python package and start the API:

```bash
uv sync
uv run ai-osm-platform
```

In another terminal:

```bash
cd frontend
npm install
npm run dev
```

Open the Vite URL shown in the terminal (normally `http://localhost:5173`). Sign in with `admin@gmail.com` / `admin123`, create an evaluator invite, and share the displayed one-time setup code with that evaluator. The evaluator selects **Set your password**, enters their invited email and code, creates a password, and then signs in.

By default, the SQLite database is created at `instance/osm.db`. SQLAlchemy creates the tables during application startup. For ongoing schema changes in a deployed environment, add and apply database migrations rather than relying on startup table creation.

The backend uses SQLAlchemy 2.x and defaults to SQLite. To use PostgreSQL, set `AI_OSM_DATABASE_URL` in `.env`, for example:

```dotenv
AI_OSM_DATABASE_URL=postgresql+psycopg://osm_user:your-password@localhost:5432/osm_platform
```

The PostgreSQL database and user must already exist and be reachable by the application. Connection pooling is configured with `AI_OSM_DB_POOL_SIZE` and `AI_OSM_DB_MAX_OVERFLOW`; defaults are 5 and 10. `AI_OSM_DATABASE_PATH` remains supported as the SQLite fallback when `AI_OSM_DATABASE_URL` is unset.

## Prototype security notes

The default admin password is intentionally convenient for local prototyping; change it with `AI_OSM_ADMIN_PASSWORD` before exposing the app to anyone else. Admin credentials are seeded only when the database has no admin account; changing the environment variable does not reset an existing password.

The application loads values from `.env` without overriding environment variables already present in the shell. `AI_OSM_ADMIN_EMAIL`, `AI_OSM_ADMIN_PASSWORD`, and `AI_OSM_JWT_SECRET` are required; startup fails clearly if one is missing. Access tokens are kept in browser session storage. The app uses a local SQLite database and a one-time setup code rather than email delivery, so the admin must securely share that code out-of-band. This prototype is not production-ready.
