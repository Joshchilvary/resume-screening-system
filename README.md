# Resume Screening System

A Django web application for screening resume batches against a job description using a rule-based matching engine. It supports account registration/login, authenticated screening, per-user database-backed history/results, and report downloads.

> Note: This project uses a deterministic, rule-based scoring engine (keyword/field matching). It is **not** a trained machine learning model and does not use an LLM.

## Main features

- User registration, login, and logout (Django session authentication).
- Authenticated resume screening workflow.
- Upload a `.txt` job description and a `.zip` of `.docx` resumes.
- Safe ZIP handling (path-traversal/zip-slip protection, extension checks, file-count and size limits).
- Rule-based parsing and scoring (skills, experience, degree, location) with existing Good/Bad threshold (`score >= 0.5`).
- Ranked results with per-resume details.
- Database-backed screening runs and results (per user).
- Per-user ownership isolation for history, result viewing, downloads, and analytics.
- Download a plain-text screening report for an owned run.
- Delete owned screening runs (POST + CSRF protected).
- Basic analytics dashboard (aggregate counts and average scores for the signed-in user).

## Technology stack

- Python 3.12 (recommended for Render; project also runs on Python 3.11 in local dev)
- Django 4.2
- Gunicorn (WSGI server for deployment)
- WhiteNoise (static file serving for deployment)
- `python-docx` / `docx2txt` for resume parsing
- SQLite (local development default) / PostgreSQL via `DATABASE_URL` (production)

## Project structure

```text
resume_matcher/
  manage.py
  requirements.txt
  .python-version
  .env.example
  resume_matcher/        # Django project (settings/urls/wsgi)
  matcher/               # Core app (auth, views, parsing, scoring, templates, models)
  matcher/migrations/    # Database migrations
```

## Application workflow

1. User registers/logs in.
2. User uploads a job description (`.txt`) and a ZIP of resumes (`.docx`).
3. The app validates file type/size and safely extracts supported resume files.
4. The job description and each resume are parsed into structured fields.
5. The matching engine computes a score and Good/Bad label per resume.
6. The screening run and per-resume results are saved to the database (atomic write).
7. The user can view history/analytics, open a result, download a report, or delete an owned run.
8. Temporary uploaded/extracted files are cleaned up after processing.

## Security and data handling (current)

- `DEBUG` defaults to `False`; production security settings are enabled when `DEBUG=False`.
- Passwords are hashed using Django's built-in authentication.
- CSRF protection is enabled; logout and delete actions require POST.
- Screening/history/result/download/analytics views require authentication.
- Record access is scoped to the signed-in owner (UUID-based result routes).
- ZIP extraction blocks traversal/unsafe paths and enforces size/count limits.
- Raw uploaded JD/ZIP/DOCX files are processed temporarily and cleaned up.
- Screening records and generated report text are stored in the database (report text may contain resume-derived information).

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

At minimum for local development:
- `DEBUG=True`
- `SECRET_KEY=...` (any non-empty value for local dev; required in production)
- `ALLOWED_HOSTS=localhost,127.0.0.1`

The app loads `.env` automatically (via `python-dotenv`).

### 4. Run migrations and start the server

```bash
python manage.py migrate
python manage.py runserver
```

Open `http://127.0.0.1:8000/`.

## Environment variables

Key variables (see `.env.example`):

- `SECRET_KEY` - Django secret key (required when `DEBUG=False`).
- `DEBUG` - `True`/`False` (defaults to `False`).
- `ALLOWED_HOSTS` - comma-separated hostnames (e.g. `localhost,127.0.0.1` or your Render domain).
- `CSRF_TRUSTED_ORIGINS` - comma-separated trusted origins (e.g. `https://your-app-name.onrender.com`).
- `DATABASE_URL` - PostgreSQL/database URL. Leave empty for local SQLite.

## Database setup

- **Local default:** SQLite (`db.sqlite3`) when `DATABASE_URL` is not set.
- **Production (Render):** set `DATABASE_URL` to your Render PostgreSQL database URL.
- Apply migrations before running/serving:

```bash
python manage.py migrate
```

## Running tests

```bash
python manage.py check
python manage.py test
```

## Render deployment (dashboard)

This project can be deployed as a Render Web Service with a Render PostgreSQL database.

### 1. Create services
- Create a Render PostgreSQL database.
- Create a Render Web Service connected to this GitHub repository.
- Set the service root directory to `resume_matcher` (the folder containing `manage.py`).

### 2. Configure environment variables
Set these in Render:

- `SECRET_KEY` = a strong random secret
- `DEBUG` = `False`
- `ALLOWED_HOSTS` = your Render service hostname (e.g. `your-app-name.onrender.com`)
- `CSRF_TRUSTED_ORIGINS` = your Render service URL (e.g. `https://your-app-name.onrender.com`)
- `DATABASE_URL` = your Render PostgreSQL database URL

`DATABASE_URL` must point to the Render PostgreSQL database.

### 3. Build and start commands

Build command:
```bash
pip install -r requirements.txt && python manage.py collectstatic --noinput && python manage.py migrate
```

Start command:
```bash
gunicorn resume_matcher.wsgi:application --bind 0.0.0.0:$PORT --workers 2 --timeout 120
```

### 4. Static files
- WhiteNoise is configured for production static-file serving.
- `collectstatic` writes to `staticfiles/`.

### 5. Health check
- Optional health endpoint: `/healthz/` (returns HTTP 200).

## Known limitations

- Resume parsing supports `.docx` resumes inside the uploaded ZIP (not `.pdf`/`.doc`).
- Scoring is keyword/rule-based and depends on configured skill/field matching; it may miss synonyms or context.
- No email verification or password-reset email flow is implemented.
- No background task queue/object storage is used; processing happens in-request.
- Screening report text/results are stored in the database and may include resume-derived personal information; define a retention policy before production use.

## License

Add a license before public distribution.
