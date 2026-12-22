"""Structured JSON logging and simple in-memory rate limiting."""

import json
import logging
import os
import sys
import time
from collections import defaultdict, deque
from datetime import datetime, timezone

# Configurable via environment variable so Docker/CI/tests can tune it easily.
DEFAULT_RATE_LIMIT_PER_MINUTE = 60
WINDOW_SECONDS = 60.0

_request_timestamps: dict[str, deque[float]] = defaultdict(deque)


class JsonFormatter(logging.Formatter):
    """Format log records as single-line JSON objects."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "message": record.getMessage(),
        }
        # Attach optional structured fields passed via extra={"fields": {...}}.
        fields = getattr(record, "fields", None)
        if isinstance(fields, dict):
            payload.update(fields)
        return json.dumps(payload)


def get_logger(name: str = "quote_api") -> logging.Logger:
    """Return a logger that writes structured JSON lines to stdout."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


def get_rate_limit() -> int:
    """Read max requests per minute per client IP from environment."""
    raw = os.getenv("RATE_LIMIT_PER_MINUTE", str(DEFAULT_RATE_LIMIT_PER_MINUTE))
    try:
        limit = int(raw)
    except ValueError:
        return DEFAULT_RATE_LIMIT_PER_MINUTE
    return limit if limit > 0 else DEFAULT_RATE_LIMIT_PER_MINUTE


def is_rate_limited(client_ip: str, now: float | None = None) -> tuple[bool, int]:
    """Check whether client_ip exceeded the per-minute limit.

    Returns (blocked, retry_after_seconds).
    """
    current = now if now is not None else time.monotonic()
    cutoff = current - WINDOW_SECONDS
    timestamps = _request_timestamps[client_ip]

    # Drop timestamps older than the 60-second window.
    while timestamps and timestamps[0] <= cutoff:
        timestamps.popleft()

    limit = get_rate_limit()
    if len(timestamps) >= limit:
        retry_after = max(1, int(WINDOW_SECONDS - (current - timestamps[0])) + 1)
        return True, retry_after

    timestamps.append(current)
    return False, 0


def reset_rate_limiter() -> None:
    """Clear stored timestamps (useful for automated tests)."""
    _request_timestamps.clear()
