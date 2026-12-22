"""Main FastAPI application for the Quote-of-the-Day API."""

import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

from src import database
from src.auth import require_admin, require_user
from src.observability import get_logger, is_rate_limited
from src.schemas import ErrorResponse, HealthOut, QuoteCreate, QuoteOut

logger = get_logger()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Run startup tasks before serving requests."""
    database.init_db()
    yield


app = FastAPI(
    title="Quote-of-the-Day API",
    version="1.0.0",
    description=(
        "A small, secure REST service for serving daily and random inspirational quotes. "
        "Protected endpoints require an API key in the `X-API-Key` header."
    ),
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
)

USER_ERROR_RESPONSES = {
    401: {"model": ErrorResponse, "description": "Missing or invalid API key."},
    429: {"model": ErrorResponse, "description": "Rate limit exceeded."},
    503: {"model": ErrorResponse, "description": "API keys are not configured on the server."},
}

ADMIN_ERROR_RESPONSES = {
    **USER_ERROR_RESPONSES,
    403: {"model": ErrorResponse, "description": "Admin API key required."},
}


def error_response(status_code: int, code: str, message: str) -> JSONResponse:
    """Return errors in one consistent JSON format."""
    body = ErrorResponse(error={"code": code, "message": message})
    return JSONResponse(status_code=status_code, content=body.model_dump())


@app.exception_handler(HTTPException)
async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
    return error_response(exc.status_code, f"HTTP_{exc.status_code}", str(exc.detail))


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    first_error = exc.errors()[0] if exc.errors() else {}
    field = ".".join(str(part) for part in first_error.get("loc", []) if part != "body")
    msg = first_error.get("msg", "Invalid input")
    message = f"{field}: {msg}" if field else msg
    return error_response(status.HTTP_422_UNPROCESSABLE_CONTENT, "VALIDATION_ERROR", message)


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, _exc: Exception) -> JSONResponse:
    return error_response(
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        "INTERNAL_ERROR",
        "An unexpected error occurred.",
    )


@app.middleware("http")
async def request_logging_and_rate_limit(request: Request, call_next):
    """Apply rate limiting, attach a request ID, and emit a JSON log line."""
    request_id = uuid.uuid4().hex[:12]
    client_ip = request.client.host if request.client else "unknown"
    start = time.perf_counter()

    # Do not rate-limit the health check so monitoring probes always work.
    if request.url.path != "/health":
        blocked, retry_after = is_rate_limited(client_ip)
        if blocked:
            response = error_response(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "RATE_LIMIT_EXCEEDED",
                "Too many requests. Please slow down and try again shortly.",
            )
            response.headers["Retry-After"] = str(retry_after)
            response.headers["X-Request-ID"] = request_id
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            logger.warning(
                "request_blocked",
                extra={
                    "fields": {
                        "request_id": request_id,
                        "method": request.method,
                        "path": request.url.path,
                        "status_code": 429,
                        "duration_ms": duration_ms,
                        "client_ip": client_ip,
                    }
                },
            )
            return response

    try:
        response = await call_next(request)
    except Exception:
        logger.exception(
            "unhandled_error",
            extra={
                "fields": {
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "client_ip": client_ip,
                }
            },
        )
        response = error_response(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "INTERNAL_ERROR",
            "An unexpected error occurred.",
        )

    duration_ms = round((time.perf_counter() - start) * 1000, 2)
    response.headers["X-Request-ID"] = request_id
    logger.info(
        "request_completed",
        extra={
            "fields": {
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
                "client_ip": client_ip,
            }
        },
    )
    return response


STATIC_INDEX = Path(__file__).parent / "static" / "index.html"


DOCS_STYLE = """
<style>
  :root {
    --bg: #f6f4ef;
    --surface: #ffffff;
    --border: #e3ded4;
    --text: #222629;
    --muted: #656b70;
    --accent: #2c4c43;
    --accent-hover: #213a33;
  }
  html, body {
    background: var(--bg) !important;
    margin: 0;
    font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  }
  .qotd-docs-header {
    background: #1f3a33;
    color: #f7f5f0;
    border-bottom: 3px solid #c7a969;
  }
  .qotd-docs-bar {
    max-width: 1120px;
    margin: 0 auto;
    padding: 18px 24px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
  }
  .qotd-docs-bar a {
    padding: 7px 14px;
    border: 1px solid rgba(255, 255, 255, 0.28);
    border-radius: 6px;
    background: rgba(255, 255, 255, 0.08);
    color: #f7f5f0;
    font-size: 13px;
    font-weight: 500;
    text-decoration: none;
  }
  .qotd-docs-bar a:hover {
    border-color: #c7a969;
    background: rgba(255, 255, 255, 0.18);
  }
  .qotd-docs-title {
    font-family: Georgia, "Times New Roman", serif;
    font-size: 20px;
    font-weight: 700;
    color: #ffffff;
  }
  .qotd-docs-sub {
    font-size: 12.5px;
    color: #c8d6d1;
    margin-top: 2px;
  }
  .qotd-docs-footer {
    background: #1a2f29;
    color: #9eb2aa;
    border-top: 1px solid #2b4a41;
    margin-top: 48px;
    padding: 18px 24px;
    font-size: 12.5px;
    text-align: center;
  }
  .swagger-ui .topbar { display: none !important; }
  .swagger-ui .wrapper { max-width: 1120px; padding: 0 24px; }
  .swagger-ui .info { margin: 28px 0 20px !important; }
  .swagger-ui .info .title {
    font-family: Georgia, "Times New Roman", serif !important;
    color: #1c2023 !important;
    font-size: 30px !important;
  }
  .swagger-ui .info .title small {
    background: #e4ded2 !important;
    color: #222629 !important;
    border-radius: 6px !important;
    padding: 4px 10px !important;
  }
  .swagger-ui .info .title small pre {
    color: #222629 !important;
  }
  .swagger-ui .info .title small.version-stamp {
    background: var(--accent) !important;
    color: #ffffff !important;
  }
  .swagger-ui .info .title small.version-stamp pre {
    color: #ffffff !important;
  }
  .swagger-ui .info p, .swagger-ui .info a { color: var(--muted) !important; }
  .swagger-ui .scheme-container {
    background: var(--surface) !important;
    border: 1px solid var(--border) !important;
    border-radius: 10px !important;
    box-shadow: 0 1px 2px rgba(24, 24, 22, 0.03) !important;
    padding: 16px 20px !important;
    margin-bottom: 24px !important;
  }
  .swagger-ui .opblock-tag {
    font-family: Georgia, "Times New Roman", serif !important;
    color: #1c2023 !important;
    border-bottom: 1px solid var(--border) !important;
  }
  .swagger-ui .opblock {
    border-radius: 8px !important;
    box-shadow: 0 1px 2px rgba(24, 24, 22, 0.03) !important;
    border-width: 1px !important;
  }
  .swagger-ui .opblock.opblock-get {
    background: #f5f9f7 !important;
    border-color: #c8d9d2 !important;
  }
  .swagger-ui .opblock.opblock-get .opblock-summary-method {
    background: var(--accent) !important;
  }
  .swagger-ui .opblock.opblock-post {
    background: #f4f7f2 !important;
    border-color: #c5d6bf !important;
  }
  .swagger-ui .opblock.opblock-post .opblock-summary-method {
    background: #3d6b4f !important;
  }
  .swagger-ui .opblock.opblock-delete {
    background: #fbf5f5 !important;
    border-color: #e4c6c6 !important;
  }
  .swagger-ui .opblock.opblock-delete .opblock-summary-method {
    background: #9a3434 !important;
  }
  .swagger-ui .btn.authorize {
    border-color: var(--accent) !important;
    color: var(--accent) !important;
    border-radius: 6px !important;
  }
  .swagger-ui .btn.authorize svg { fill: var(--accent) !important; }
  .swagger-ui .btn.execute {
    background: var(--accent) !important;
    border-color: var(--accent) !important;
    border-radius: 6px !important;
  }
  .swagger-ui .btn.execute:hover {
    background: var(--accent-hover) !important;
  }
  .swagger-ui .btn { border-radius: 6px !important; box-shadow: none !important; }
  .swagger-ui section.models {
    background: var(--surface) !important;
    border: 1px solid var(--border) !important;
    border-radius: 10px !important;
    margin-bottom: 24px !important;
  }
</style>
<div class="qotd-docs-header">
  <div class="qotd-docs-bar">
    <div>
      <div class="qotd-docs-title">Quote of the Day &middot; API Reference</div>
      <div class="qotd-docs-sub">Interactive OpenAPI 3.1 documentation for REST API v1</div>
    </div>
    <a href="/">&larr; Back to app</a>
  </div>
</div>
"""

DOCS_FOOTER = """
<div class="qotd-docs-footer">
  &copy; 2026 Quote-of-the-Day Service &middot; REST API v1
  &middot; Python &middot; FastAPI &middot; SQLite
</div>
"""


@app.get("/", include_in_schema=False)
def web_ui() -> FileResponse:
    """Serve the simple human-friendly web page for the API."""
    return FileResponse(STATIC_INDEX)


@app.get("/docs", include_in_schema=False)
def custom_docs() -> HTMLResponse:
    """Serve Swagger UI styled to match the web page."""
    swagger = get_swagger_ui_html(
        openapi_url=app.openapi_url or "/openapi.json",
        title="Quote-of-the-Day API — Docs",
    )
    html = (
        swagger.body.decode("utf-8")
        .replace("<body>", f"<body>{DOCS_STYLE}", 1)
        .replace("</body>", f"{DOCS_FOOTER}</body>", 1)
    )
    return HTMLResponse(content=html)


@app.get(
    "/health",
    response_model=HealthOut,
    tags=["System"],
    responses={503: {"model": HealthOut, "description": "Database is unreachable."}},
)
def health_check() -> HealthOut | JSONResponse:
    """Confirm the API and SQLite database are both healthy."""
    if not database.check_db():
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "degraded", "database": "unreachable"},
        )
    return HealthOut(status="ok", database="ok")


@app.get(
    "/v1/quotes/random",
    response_model=QuoteOut,
    tags=["Quotes"],
    responses={
        **USER_ERROR_RESPONSES,
        404: {"model": ErrorResponse, "description": "No quotes available."},
    },
)
def get_random_quote(_role: str = Depends(require_user)) -> QuoteOut:
    """Return a random quote."""
    quote = database.get_random_quote()
    if quote is None:
        raise HTTPException(status_code=404, detail="No quotes available.")
    return QuoteOut(**quote)


@app.get(
    "/v1/quotes/daily",
    response_model=QuoteOut,
    tags=["Quotes"],
    responses={
        **USER_ERROR_RESPONSES,
        404: {"model": ErrorResponse, "description": "No quotes available."},
    },
)
def get_daily_quote(_role: str = Depends(require_user)) -> QuoteOut:
    """Return today's quote (same quote for the entire day)."""
    quote = database.get_daily_quote()
    if quote is None:
        raise HTTPException(status_code=404, detail="No quotes available.")
    return QuoteOut(**quote)


@app.get(
    "/v1/quotes",
    response_model=list[QuoteOut],
    tags=["Quotes"],
    responses=USER_ERROR_RESPONSES,
)
def list_quotes(_role: str = Depends(require_user)) -> list[QuoteOut]:
    """Return all quotes."""
    return [QuoteOut(**row) for row in database.list_quotes()]


@app.post(
    "/v1/quotes",
    response_model=QuoteOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Quotes"],
    responses={
        **ADMIN_ERROR_RESPONSES,
        422: {"model": ErrorResponse, "description": "Input validation error."},
    },
)
def create_quote(payload: QuoteCreate, role: str = Depends(require_admin)) -> QuoteOut:
    """Add a new quote (admin API key required)."""
    saved = database.add_quote(payload.text, payload.author, created_by=role)
    return QuoteOut(**saved)


@app.delete(
    "/v1/quotes/{quote_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Quotes"],
    responses={
        **ADMIN_ERROR_RESPONSES,
        404: {"model": ErrorResponse, "description": "Quote not found."},
    },
)
def remove_quote(quote_id: int, _role: str = Depends(require_admin)) -> None:
    """Delete a quote by id (admin API key required)."""
    deleted = database.delete_quote(quote_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Quote not found.")
