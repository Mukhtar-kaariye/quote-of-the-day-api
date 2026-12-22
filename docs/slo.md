# Service Level Objectives (SLOs) — Quote-of-the-Day API

**Version:** 1.0.0

This document defines two Service Level Objectives for the Quote-of-the-Day API, why they were chosen, how they are measured, and the resilience measure supporting them.

---

## SLO 1: Availability

- **Target:** **99.5%** of valid requests to `/health` and `/v1/quotes/*` succeed without server errors (`HTTP 5xx`) over a rolling 30-day window.
- **Error budget:** `0.5%` (approximately 3.6 hours of unplanned downtime per 30-day month).
- **Measurement:** Computed from structured JSON logs emitted to stdout (`status_code` field). Client errors (`401`, `403`, `404`, `422`, `429`) are excluded from server-side availability failures because they indicate expected client or rate-limit behavior rather than service outages.
- **Justification:** This is a small, non-critical informational service backed by a single local SQLite file. Requiring `99.99%` availability would demand multi-region redundancy and significant operational cost that do not fit the project scope, while `99.5%` still gives users a reliably reachable service and leaves a practical window for updates and maintenance.

---

## SLO 2: Response Time (Latency)

- **Target:** **95% (p95)** of API requests complete in **200 ms or less** over a rolling 30-day window.
- **Measurement:** Computed from the `duration_ms` field emitted on every `request_completed` JSON log line.
- **Justification:** Reads and writes operate on a small local SQLite table with simple indexed queries; observed local response times during testing are typically 5–15 ms. A `200 ms` p95 target ensures responses feel instantaneous to users and API clients while allowing headroom for container overhead and occasional concurrent disk writes.

---

## Observability & Resilience

- **Structured logging:** Every request writes one JSON line to stdout containing `timestamp`, `level`, `message`, `request_id`, `method`, `path`, `status_code`, `duration_ms`, and `client_ip`.
- **Request tracing:** Every HTTP response includes an `X-Request-ID` header matching its log line.
- **Health endpoint:** `GET /health` executes `SELECT 1` against SQLite and returns `200 {"status": "ok", "database": "ok"}` when healthy or `503 {"status": "degraded", "database": "unreachable"}` when degraded.
- **Resilience measure (rate limiting):** A sliding-window in-memory rate limiter enforces a configurable ceiling (`RATE_LIMIT_PER_MINUTE`, default `60` requests/min per client IP). Requests above the limit receive `429 Too Many Requests` with a `Retry-After` header. `GET /health` is intentionally exempted so uptime probes continue working even if a client is throttled.
- **Safe error handling:** Unhandled exceptions are caught, logged with stack traces server-side, and returned as generic `500` JSON responses without crashing the server.
