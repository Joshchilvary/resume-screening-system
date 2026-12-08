# Resume Screening Website

A Django web application for screening resume batches against a job description using a rule-based matching engine. It extracts key fields (skills, degree, experience, location), scores each resume, and provides ranked results, result history, and simple analytics.

> Note: This project uses a deterministic, rule-based scoring engine (keyword/field matching). It is **not** a trained machine learning model and does not use an LLM.

## Main features

- Upload a `.txt` job description and a `.zip` of `.docx` resumes.
- Rule-based parsing and scoring (skills, experience, degree, location).
- Ranked results with per-resume details and a downloadable report.
- Screening history (view/download/delete past reports).
- Basic analytics dashboard (aggregate counts and average scores).
- Upload validation and safe ZIP extraction (path traversal protection, size limits).

## Technology stack

- Python 3.11+ (developed/tested with Python 3.11)
- Django 4.2 (LTS)
- `python-docx` / `docx2txt` for resume parsing
- SQLite (local development) / PostgreSQL via `DATABASE_URL` (production)

## Project structure (repository root)

```text
resume_matcher/
  manage.py
  requirements.txt
  resume_matcher/        # Django project (settings/urls/wsgi)
  matcher/               # Core app (views, parsing, scoring, templates)
  media/                 # Generated at runtime (uploads, outputs) - not committed
```

Runtime folders such as `media/`, `temp_uploads/`, `db.sqlite3`, and sample `data/` are ignored by git (see `.gitignore`).

## Application workflow

1. User uploads a job description (`.txt`) and a ZIP of resumes (`.docx`).
2. The app validates file type/size and safely extracts the ZIP.
3. The job description and each resume are parsed into structured fields.
4. The matching engine computes a score and label per resume.
5. Results are saved as a timestamped text report under `media/output/` and shown in the UI.
6. History and analytics read from the saved reports.

## Local development setup

### 1. Create and activate a virtual environment

Windows (PowerShell):
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

macOS/Linux:
```bash
python -m venv .venv
source .venv/bin/activate
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure environment variables

Copy `.env.example` to `.env` and set values as needed:

```bash
# Windows PowerShell
Copy-Item .env.example .env
```

At minimum set:
- `SECRET_KEY` (required when `DEBUG=False`)
- `DEBUG=True` for local development
- `ALLOWED_HOSTS=localhost,127.0.0.1`

The app loads `.env` automatically (via `python-dotenv`).

### 4. Run migrations and start the server

```bash
python manage.py migrate
python manage.py runserver
```

Open `http://127.0.0.1:8000/`.

## Environment configuration

See `.env.example` for the full list. Key variables:

- `SECRET_KEY` — Django secret key (keep private).
- `DEBUG` — `True`/`False` (defaults to `False`).
- `ALLOWED_HOSTS` — comma-separated hostnames.
- `CSRF_TRUSTED_ORIGINS` — comma-separated trusted origins (e.g. `https://your-app.onrender.com`).
- `DATABASE_URL` — when set, used to configure the database (recommended for production/PostgreSQL). When empty, SQLite is used.

## Database configuration

- **Local default:** SQLite at `db.sqlite3` (no extra config).
- **Production:** set `DATABASE_URL` (e.g. a Render PostgreSQL internal URL). The settings use `dj-database-url` when `DATABASE_URL` is provided.

## Running tests

```bash
python manage.py test
```

For a quick project sanity check:

```bash
python manage.py check
```

## Security notes (current state)

- Secrets and debug settings are environment-driven; `DEBUG` defaults to `False`.
- Uploads are validated by extension and size.
- ZIP extraction is guarded against path traversal and zip-slip; only `.docx` resumes are processed.
- Result viewing/downloading is restricted to app-generated report filenames within the output directory.
- CSRF protection remains enabled.

## Future Render deployment requirements

This repo is prepared for a Render deployment, but **deployment is not performed here**. Before deploying:

1. **Environment:** set `SECRET_KEY`, `DEBUG=False`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, and `DATABASE_URL` in Render.
2. **Build/start (typical):**
   - Build: `pip install -r requirements.txt && python manage.py collectstatic --noinput`
   - Start: `gunicorn resume_matcher.wsgi:application`
3. **Static files:** `collectstatic` is configured (`STATIC_ROOT=staticfiles`), but this project does not include a WhiteNoise/static-file middleware setup by default. Configure static file serving on Render (or add WhiteNoise) before deployment.
4. **Persistent storage (important):** screening history and generated reports are written to the local filesystem (`media/output/`). On Render, the web service filesystem is **ephemeral** (and not shared across instances), so reports/history will be lost on redeploy/restart and will not work reliably with multiple instances.
   - **Recommended production options (choose one before go-live):**
     - Move report metadata + results into the database (and store the original uploads only if needed), or
     - Store generated reports/uploads on durable object storage (e.g. S3-compatible) and keep only references in the DB.
   - Until one of these is implemented, treat history/reports as non-persistent in production.
5. **HTTPS/security:** production security headers are enabled when `DEBUG=False` (see `settings.py`); confirm Render proxy/HTTPS settings.

## Known limitations

- Resume parsing supports `.docx` resumes inside the uploaded ZIP (not `.pdf`/`.doc`).
- Scoring is keyword/rule-based and depends on the configured skill list; it may miss synonyms or context.
- Local filesystem storage is used for generated reports (see persistence note above).

## License

Add a license before public distribution.
