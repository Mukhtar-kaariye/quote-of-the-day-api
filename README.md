# Quote-of-the-Day API

A small, secure REST web service built with **Python**, **FastAPI**, and **SQLite** for serving daily and random inspirational quotes, complete with OpenAPI documentation, API key access control, structured JSON logging, rate limiting, automated tests, Docker packaging, and a CI pipeline.

---

## Author & Group Information

- **Author:** Mukhtar Abdiwali Omar
- **Group Number: M636i

---

## Features & Endpoints

All API endpoints live under `/v1` except the public health probe (`/health`) and optional browser pages (`/` and `/docs`).

| Method | Path | Access | Description |
|---|---|---|---|
| `GET` | `/health` | Public | Checks API and SQLite database health (`200` / `503`) |
| `GET` | `/v1/quotes/daily` | User or Admin | Returns today's consistent quote |
| `GET` | `/v1/quotes/random` | User or Admin | Returns one random quote |
| `GET` | `/v1/quotes` | User or Admin | Lists all stored quotes |
| `POST` | `/v1/quotes` | Admin only | Adds a new quote (`201 Created`) |
| `DELETE` | `/v1/quotes/{quote_id}` | Admin only | Deletes a quote by ID (`204 No Content`) |
| `GET` | `/` | Public | Minimal web interface for testing quotes |
| `GET` | `/docs` | Public | Interactive Swagger / OpenAPI 3.1 documentation |

All error responses use a consistent JSON format:

```json
{
  "error": {
    "code": "HTTP_401",
    "message": "Missing API key. Send it in the X-API-Key header."
  }
}
```

---

## Project Structure

```text
.
├── .github/workflows/ci.yml   # Automated CI: ruff, pytest + coverage, pip-audit
├── docs/
│   ├── openapi.json           # Exported OpenAPI 3.1 specification
│   ├── security.md            # Risks, mitigations, and pip-audit scan report
│   ├── slo.md                 # Two SLOs with justification and observability notes
│   └── CHANGELOG.md           # Semantic version release history (up to 1.0.0)
├── src/
│   ├── auth.py                # X-API-Key auth and user/admin role checks
│   ├── database.py            # SQLite schema, 15 starter quotes, CRUD helpers
│   ├── main.py                # FastAPI app, middleware, routes, styled /docs
│   ├── observability.py       # JSON logger and per-IP rate limiter
│   ├── schemas.py             # Pydantic validation and response models
│   └── static/index.html      # Minimal self-contained web UI
├── tests/
│   └── test_api.py            # Automated API tests (11 tests, 96% coverage)
├── .dockerignore
├── .env.example               # Safe template of required environment variables
├── .gitignore
├── Dockerfile
├── pyproject.toml             # ruff and pytest configuration
├── requirements.txt           # Runtime dependencies
└── requirements-dev.txt       # Development, test, lint, and audit dependencies
```

---

## Configuration & Authentication Credentials

This service reads all configuration from **environment variables**. No secrets are stored in the repository.

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `USER_API_KEY` | Yes (or admin) | *(none)* | Read-only API key for `GET /v1/quotes*` |
| `ADMIN_API_KEY` | Yes (or user) | *(none)* | Full-access key (adds `POST` and `DELETE`) |
| `DATABASE_PATH` | No | `data/quotes.db` | Path to the SQLite database file |
| `RATE_LIMIT_PER_MINUTE` | No | `60` | Max requests/minute per client IP (excluding `/health`) |
| `PORT` | No | `8000` | Port used by the server and Docker container |

### How to obtain and use credentials

1. Generate your own random keys (do **not** commit them to Git). For example, in PowerShell:

   ```powershell
   python -c "import secrets; print('USER_API_KEY=' + secrets.token_urlsafe(24)); print('ADMIN_API_KEY=' + secrets.token_urlsafe(24))"
   ```

2. Supply those values as environment variables (see `.env.example` for reference).
3. Send the key on every `/v1/quotes*` request using the **`X-API-Key`** header:

   ```powershell
   curl.exe -H "X-API-Key: your-user-key" http://127.0.0.1:8000/v1/quotes/daily
   ```

   Or click **Authorize** inside `http://127.0.0.1:8000/docs` and paste your key.

---

## Local Installation & Running (PowerShell)

1. **Create a virtual environment and install dependencies:**

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\pip.exe install -r requirements-dev.txt
   ```

2. **Set your environment variables and start the server:**

   ```powershell
   $env:USER_API_KEY = "my-user-key"
   $env:ADMIN_API_KEY = "my-admin-key"
   .\.venv\Scripts\python.exe -m uvicorn src.main:app --reload
   ```

3. Open **`http://127.0.0.1:8000/`** for the web UI or **`http://127.0.0.1:8000/docs`** for the interactive API docs.

---

## Testing, Linting & Security Scanning

Run the same checks executed by the CI pipeline:

```powershell
# Linter
.\.venv\Scripts\ruff.exe check src tests

# Automated tests with coverage
.\.venv\Scripts\pytest.exe --cov=src --cov-report=term-missing

# Dependency vulnerability scan
.\.venv\Scripts\pip-audit.exe -r requirements.txt
```

---

## Running with Docker (Single Command)

1. **Build the container image:**

   ```powershell
   docker build -t quote-of-the-day-api:1.0.0 .
   ```

2. **Start the container with environment variables:**

   ```powershell
   docker run --rm -p 8000:8000 -e USER_API_KEY="my-user-key" -e ADMIN_API_KEY="my-admin-key" quote-of-the-day-api:1.0.0
   ```

To persist quotes between container restarts, mount a local volume at `/app/data`:

```powershell
docker run --rm -p 8000:8000 -v qotd_data:/app/data -e DATABASE_PATH=/app/data/quotes.db -e USER_API_KEY="my-user-key" -e ADMIN_API_KEY="my-admin-key" quote-of-the-day-api:1.0.0
```

---

## Documentation Links

- [OpenAPI 3.1 Specification](docs/openapi.json)
- [Security Notes & Dependency Scan Report](docs/security.md)
- [Service Level Objectives (SLOs)](docs/slo.md)
- [Changelog](docs/CHANGELOG.md)
