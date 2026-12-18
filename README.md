# OSM | AI-Assisted Answer-Sheet Ingestion

OSM is a full-stack prototype for turning scanned answer sheets into structured, page-grounded content. Upload a PDF or image, extract handwritten text and visual content with a vision-capable language model, then inspect the result beside the original page.

> **Project status:** Prototype. Extracted content is intended for human review; it is not an autonomous marking or grading system.

## Product screenshots

Add the requested PNG screenshots to `screenshots/` using these exact filenames:

### OSM1 — Initial upload

Show the initial answer-sheet upload screen.

![OSM1: initial upload screen](screenshots/OSM1.png)

### OSM2 — Split view with bounding boxes

Show the source page with bounding-box overlays beside the extracted content blocks and their bounding-box coordinates.

![OSM2: split view with bounding-box overlays and extracted content](screenshots/OSM2.png)

### OSM3 — Split view with unified Markdown

Show the source page beside the unified Markdown view.

![OSM3: split view with unified Markdown](screenshots/OSM3.png)

## What it does

- Accepts PDF, PNG, JPEG, and WEBP uploads, with upload progress and clear validation errors.
- Renders PDFs into page images and normalizes uploaded images for document review.
- Stores original files, rendered pages, and sketch crops in MinIO-compatible object storage; stores document and extraction metadata in a relational database.
- Extracts page content through Gemini/Gemma or Groq-hosted models. The configured provider is tried first, with fallback to another configured provider.
- Represents extracted content as ordered text, equation, diagram, and sketch blocks with normalized page coordinates.
- Lets reviewers navigate pages, zoom, pan, rotate, and compare the source page with extracted content. Selecting a block links its content card to its page overlay.
- Renders Markdown, mathematical notation, Mermaid diagrams, and sketch crops. The unified view can be copied as Markdown.
- Supports extracting a single page or all pages in a document.

### Processing limits

The current implementation accepts files up to 30 MB and PDFs up to 50 pages. PDFs are rendered at 150 DPI. These are product limits, not performance or user-impact measurements.

## Screens and workflow

1. **Upload:** Drop a supported answer sheet into the workspace or choose a file.
2. **Prepare:** The API validates the file, renders its pages, stores the original and page images, and creates document records.
3. **Extract:** Choose an available model provider and extract one page or all pages. The API validates structured model output and stores ordered blocks and sketch crops.
4. **Review:** Inspect the page and extracted content side by side, use the overlays to check page locations, or switch to unified Markdown.

## Architecture

```text
frontend/                 React + TypeScript + Vite application
  src/api/                Document API client
  src/components/         Upload, canvas, page navigation, and content review UI
  src/types/              Document and extraction types

backend/app/
  main.py                 FastAPI application and startup lifecycle
  routers/documents.py    Upload, list, retrieve, extract, and delete endpoints
  services/ingestion.py   PDF/image normalization and PDF page rendering
  services/extractor.py   Gemini/Groq structured extraction and sketch crops
  services/storage.py     MinIO/S3-compatible object storage
  models.py               SQLAlchemy document, page, and block models
  schemas.py              API and extraction schemas
```

### API

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `POST` | `/api/documents/upload` | Validate, render, store, and register a document |
| `GET` | `/api/documents` | List document summaries |
| `GET` | `/api/documents/{doc_id}` | Retrieve a document and its pages and extracted blocks |
| `POST` | `/api/documents/{doc_id}/extract` | Extract all pages, or one page with `?page_number=1`; optionally select `?provider=gemini` or `?provider=groq` |
| `DELETE` | `/api/documents/{doc_id}` | Delete a document and its stored objects |

Interactive API documentation is available at `/docs` when the backend is running.

## Run locally

### Prerequisites

- Python 3.11 or newer
- Node.js and npm
- [uv](https://docs.astral.sh/uv/)
- A reachable MinIO or S3-compatible service
- At least one supported model-provider API key for extraction

### Configure

Create a root-level `.env` file and configure the database, object storage, and at least one extraction provider. For local development:

```dotenv
AI_OSM_DATABASE_URL=sqlite:///./instance/osm.db
AI_OSM_MINIO_ENDPOINT=localhost:9000
AI_OSM_MINIO_ACCESS_KEY=replace-with-your-local-access-key
AI_OSM_MINIO_SECRET_KEY=replace-with-your-local-secret-key
AI_OSM_MINIO_BUCKET=answer-sheets
AI_OSM_MINIO_SECURE=false

GEMINI_API_KEY=replace-with-your-gemini-api-key
# Optional alternative/fallback provider:
GROQ_API_KEY=
LLM_PRIMARY_PROVIDER=gemini
```

The bucket is created during API startup if it does not exist. Keep API keys and storage credentials in the backend environment; do not put them in frontend variables or commit them.

### Start the backend

From the repository root:

```bash
uv sync
uv run uvicorn app.main:app --reload
```

### Start the frontend

In another terminal:

```bash
cd frontend
npm ci
npm run dev
```

Open the Vite URL printed in the terminal (normally `http://localhost:5173`). The frontend uses `http://localhost:8000` as its default API URL; set `VITE_API_URL` in the frontend environment if the API is hosted elsewhere.

The application initializes database tables at startup. SQLite is the local default; PostgreSQL is supported by setting `AI_OSM_DATABASE_URL` to a PostgreSQL URL accepted by SQLAlchemy's async driver configuration.

## Access control and evaluator management

`[REDACTED: access-control and evaluator-management feature details.]`

This material is intentionally redacted. Access control is not part of the current tracked upload-and-extraction workflow documented above.

## Technology

- **Frontend:** React 18, TypeScript, Vite, Canvas API, React Markdown, remark/rehype, KaTeX, Mermaid
- **Backend:** Python, FastAPI, Pydantic, HTTPX, asyncio, SQLAlchemy 2
- **AI integrations:** Gemini/Gemma and Groq-hosted vision-capable models
- **Document processing:** PyMuPDF, Pillow
- **Persistence and storage:** SQLite or PostgreSQL, MinIO/S3-compatible object storage
