# Security Notes — Quote-of-the-Day API

**Version:** 1.0.0  
**Scope:** Backend REST API (`/v1/quotes/*`), health endpoint (`/health`), SQLite storage, and minimal web UI (`/`).

---

## 1. Security Model Overview

The service uses API key authentication passed in the `X-API-Key` HTTP header with two roles:

- **User (`USER_API_KEY`)**: Read-only access (`GET /v1/quotes`, `GET /v1/quotes/daily`, `GET /v1/quotes/random`).
- **Admin (`ADMIN_API_KEY`)**: Read and write access (adds `POST /v1/quotes` and `DELETE /v1/quotes/{quote_id}`).
- **Public**: `GET /health` (for uptime probes only; exposes no sensitive data) and static UI shell (`/`).

All keys are supplied through environment variables (`USER_API_KEY`, `ADMIN_API_KEY`). No real credentials are committed to the repository; `.env.example` contains placeholder names only, and `.env` is excluded by `.gitignore`.

---

## 2. Main Risks and Mitigations

| Risk | Mitigation Implemented |
|---|---|
| **Unauthorized access** | All `/v1/quotes/*` endpoints require a valid `X-API-Key`. Missing or invalid keys return `401 Unauthorized`. |
| **Privilege escalation** | Write/delete endpoints (`POST`, `DELETE`) enforce `require_admin`. Valid user keys receive `403 Forbidden`. |
| **Fail-open misconfiguration** | If neither `USER_API_KEY` nor `ADMIN_API_KEY` is configured, the API fails closed and returns `503 Service Unavailable`. |
| **Timing attacks on secret comparison** | Keys are compared with `hmac.compare_digest()` instead of `==`. |
| **Secrets committed to Git** | `.gitignore` excludes `.env`, `.env.*`, and `*.db`. Runtime config comes strictly from environment variables. |
| **SQL injection** | Every SQLite query uses parameterized placeholders (`?`), never string concatenation. |
| **Cross-site scripting (XSS)** | The web UI inserts quote text and errors via DOM `textContent` rather than `innerHTML`. |
| **Abuse / request flooding** | Sliding-window per-IP rate limiting (default `60` req/min via `RATE_LIMIT_PER_MINUTE`) returns `429 Too Many Requests` with `Retry-After`. |
| **Invalid input / oversized payloads** | Pydantic schemas (`QuoteCreate`) enforce length bounds (`text`: 5–300 chars, `author`: 2–100 chars). Invalid payloads return `422`. |
| **Information leakage in errors & logs** | Unhandled exceptions return a generic `500` JSON body (`INTERNAL_ERROR`). Structured JSON logs never record `X-API-Key` values or headers. |
| **Container privilege risk** | The `Dockerfile` creates and runs as a non-root user (`appuser`) and installs only runtime dependencies (`requirements.txt`). |

---

## 3. Dependency Vulnerability Scan (`pip-audit`)

Scan command:

```text
pip-audit -r requirements.txt
```

### Initial Scan Findings

Scanning the initial pinned versions (`fastapi==0.115.6`, `uvicorn==0.34.0`) detected **7 known vulnerabilities** in the transitive dependency **`starlette 0.41.3`**:

| Package | Installed Version | Vulnerability ID | Minimum Fix Version | Action Taken |
|---|---|---|---|---|
| `starlette` | `0.41.3` | `PYSEC-2026-161` | `1.0.1` | Upgraded `fastapi` & `uvicorn` |
| `starlette` | `0.41.3` | `PYSEC-2026-249` | `1.3.1` | Upgraded `fastapi` & `uvicorn` |
| `starlette` | `0.41.3` | `PYSEC-2026-248` | `1.3.0` | Upgraded `fastapi` & `uvicorn` |
| `starlette` | `0.41.3` | `PYSEC-2026-1942` | `0.49.1` | Upgraded `fastapi` & `uvicorn` |
| `starlette` | `0.41.3` | `PYSEC-2026-1941` | `0.47.2` | Upgraded `fastapi` & `uvicorn` |
| `starlette` | `0.41.3` | `PYSEC-2026-2281` | `1.1.0` | Upgraded `fastapi` & `uvicorn` |
| `starlette` | `0.41.3` | `PYSEC-2026-2280` | `1.1.0` | Upgraded `fastapi` & `uvicorn` |

### Remediation & Re-Scan Result

- Updated `requirements.txt` from `fastapi==0.115.6` / `uvicorn==0.34.0` to **`fastapi==0.168.4`** / **`uvicorn==0.58.0`**, which upgraded `starlette` to **`1.11.2`**.
- Re-ran `pytest --cov=src` to confirm all tests still pass (11/11 passed, 96% coverage).
- Re-ran `pip-audit -r requirements.txt`:
  - **Result:** `No known vulnerabilities found` (exit code `0`).

The automated CI pipeline runs `pip-audit -r requirements.txt` on every push and pull request and fails the build if any new vulnerability is introduced.

---

## 4. Residual Risks & Future Improvements

- Rate limiting is stored in memory per process; a multi-instance deployment should move counters to a shared store (e.g., Redis).
- API keys are static environment variables; a production deployment should add HTTPS termination via a reverse proxy, key rotation, and per-user hashed keys stored in the database.
- Client IP detection uses `request.client.host`; behind a reverse proxy, trusted `X-Forwarded-For` handling would be required.
