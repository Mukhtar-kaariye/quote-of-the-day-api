# Changelog

All notable changes to the Quote-of-the-Day API are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-22

### Added
- Documented OpenAPI response schemas for all error status codes (`401`, `403`, `404`, `422`, `429`, `503`) and exported `docs/openapi.json`.
- Security documentation with `pip-audit` findings and remediation (`docs/security.md`).
- Service Level Objectives documentation defining availability and p95 latency targets (`docs/slo.md`).
- Project changelog (`docs/CHANGELOG.md`) and complete setup, container, and credential guide (`README.md`).
- Non-root `Dockerfile` and `.dockerignore` for single-command container startup with environment-based configuration.
- GitHub Actions CI workflow (`.github/workflows/ci.yml`) running `ruff`, `pytest` with coverage reporting, and `pip-audit`.

### Changed
- Bumped API version from `0.1.0` to `1.0.0` for the first complete release.
- Replaced deprecated `HTTP_422_UNPROCESSABLE_ENTITY` constant with `HTTP_422_UNPROCESSABLE_CONTENT`.

## [0.4.0] - 2026-12-22

### Added
- Automated `pytest` suite (`tests/test_api.py`) covering auth, RBAC, validation, database errors, empty DB, UI/docs routes, OpenAPI spec parity, and rate limiting (11 tests, 96% coverage).
- `pyproject.toml` configuration for `ruff` and `pytest`.
- Development dependencies file (`requirements-dev.txt`).

### Security
- Ran `pip-audit` and resolved 7 vulnerabilities in transitive dependency `starlette 0.41.3` by upgrading `fastapi` to `0.168.4` and `uvicorn` to `0.58.0` (`starlette 1.11.2`).

## [0.3.0] - 2026-12-22

### Added
- Structured JSON request logging with `X-Request-ID` header and latency (`duration_ms`).
- Per-IP sliding-window rate limiter (`RATE_LIMIT_PER_MINUTE`, default `60`) returning `429` and `Retry-After`.
- Database connectivity check (`SELECT 1`) inside `GET /health`.
- Minimal web UI at `/` and matching styled Swagger UI at `/docs`, with 15 starter quotes.

## [0.2.0] - 2026-12-22

### Added
- API key authentication via `X-API-Key` header using `hmac.compare_digest()`.
- Role-based access control separating read-only `USER_API_KEY` and read/write `ADMIN_API_KEY`.
- Fail-closed behavior (`503`) when no API keys are configured.
- `.env.example` template for environment variables.

## [0.1.0] - 2026-12-22

### Added
- Initial project structure (`src/`, `tests/`, `docs/`, `.gitignore`, `README.md`).
- Core FastAPI REST service under `/v1/quotes` with SQLite storage and starter quotes.
- Pydantic input validation and consistent JSON error response wrapper.
