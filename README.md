# AI OSM Platform

Prototype sign-in, evaluator management, and human-reviewed model-answer workflow for the AI-assisted on-screen marking platform. The FastAPI package lives under `backend/ai_osm_platform`; the React application lives under `frontend/`.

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

Administrators can configure one organization name, create subjects with editable variants (A–D by default), invite evaluators, and assign the same subject variant to multiple evaluators. Removing an evaluator deactivates the account rather than deleting it; existing assignment records remain. Admins and evaluators assigned to a variant can create assessments, upload question papers and context, generate model answers with Gemini, and edit drafts. Only admins can publish reviewed answer sets.

## What is included

- Admin account bootstrapped as `admin@gmail.com` with the prototype password `admin123`.
- Admin-only evaluator invitations, shown once as a one-time setup code.
- Evaluator password activation and later sign-in.
- A single organization profile, configurable subjects and variants, and evaluator-to-variant assignments.
- Evaluator deactivation that prevents sign-in while preserving assignments and history.
- Assessment records linked to subject variants, with original uploads stored in MinIO.
- Gemini-generated, per-question model answers and marking rubrics with page-relative source regions.
- Human-editable answer drafts, reviewed status, and admin-only publishing; earlier answer-set versions are retained.
- Admin-only removal of an assessment and its uploaded files and answer sets, or removal of any individual answer-set version, including published versions.
- An admin-only answer evaluation workspace that transcribes answer-script PDFs with Google (Gemma) or Groq, allows human edits, and saves approved transcriptions.
- A PDF.js question-paper viewer with SVG question-region highlights.
- Password hashes stored with bcrypt and API access tokens signed as JWTs.
- SQLAlchemy persistence with SQLite by default and PostgreSQL support through a database URL.

## Run locally

Copy `.env_example` to `.env` in the project root, then set `AI_OSM_JWT_SECRET` to a generated random value. The prototype admin account is bootstrapped from the `AI_OSM_ADMIN_EMAIL` and `AI_OSM_ADMIN_PASSWORD` environment variables; the password is bcrypt-hashed before it is stored. Never commit `.env`; it is ignored by git.

For answer generation and Google answer-text extraction, create a Gemini API key in [Google AI Studio](https://aistudio.google.com/apikey) and set `GEMINI_API_KEY` in the project-root `.env`. The key is used only by the backend; do not put it in a frontend environment file. Set `AI_OSM_GEMINI_MODEL` to a model available to the configured key (the example defaults to `gemma-4-31b-it`).

For Groq answer-script transcription, set `GROQ_API_KEY` and `GROQ_MODEL` in the project-root `.env`. The admin-only evaluation tab lets you choose Google (Gemma) or Groq and sends rendered PDF page images to the selected provider in batches; extracted text can be edited before approval. `GROQ_MODEL` defaults to `qwen/qwen3.8-27b`; `AI_OSM_GROQ_MODEL` can also be used and takes precedence.

Configure MinIO in the same `.env` with `AI_OSM_MINIO_ENDPOINT`, `AI_OSM_MINIO_ACCESS_KEY`, `AI_OSM_MINIO_SECRET_KEY`, `AI_OSM_MINIO_BUCKET`, and `AI_OSM_MINIO_SECURE`. The endpoint is a host and optional port, such as `localhost:9000`, not a URL. The app creates the configured bucket if it does not exist. Without MinIO credentials, assessment uploads fail with an explicit service error; without a Gemini key, generation is unavailable.

The first version accepts PDF, PNG/JPEG, and DOCX question papers, and those formats plus UTF-8 TXT as context. DOCX files are converted to PDF for preview and model input, so LibreOffice must be installed and available as `AI_OSM_OFFICE_CONVERTER`. Uploads are limited to 25 MB per file, 100 pages per PDF, and five context files by default; the limits can be changed through the `AI_OSM_*` settings in `.env`. TXT files are context-only.

Assessment upload stores originals in MinIO and saves file references, context, model-answer sets, editable rubric data, and validated page-relative overlay coordinates in the SQL database. Gemini receives the uploaded question paper and supporting context for each generation request. The backend asks Google to delete temporary Gemini file uploads after generation. A missing or invalid coordinate produces no PDF highlight; it does not block saving or reviewing the answer. Generated answers and locations are suggestions and must be checked by a human before marking reviewed. Admins publish reviewed sets; publishing a newer set preserves the previous one as superseded.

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
