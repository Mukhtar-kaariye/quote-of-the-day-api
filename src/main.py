"""Main FastAPI application for the Quote-of-the-Day API."""

from contextlib import asynccontextmanager
from pathlib import Path
import time
import uuid

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse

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
    version="0.1.0",
    description="A small REST service for serving inspirational quotes.",
    lifespan=lifespan,
)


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
    return error_response(status.HTTP_422_UNPROCESSABLE_ENTITY, "VALIDATION_ERROR", message)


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


@app.get("/", include_in_schema=False)
def web_ui() -> FileResponse:
    """Serve the simple human-friendly web page for the API."""
    return FileResponse(STATIC_INDEX)


@app.get("/health", response_model=HealthOut, tags=["System"])
def health_check() -> HealthOut | JSONResponse:
    """Confirm the API and SQLite database are both healthy."""
    if not database.check_db():
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "degraded", "database": "unreachable"},
        )
    return HealthOut(status="ok", database="ok")


@app.get("/v1/quotes/random", response_model=QuoteOut, tags=["Quotes"])
def get_random_quote(_role: str = Depends(require_user)) -> QuoteOut:
    """Return a random quote."""
    quote = database.get_random_quote()
    if quote is None:
        raise HTTPException(status_code=404, detail="No quotes available.")
    return QuoteOut(**quote)


@app.get("/v1/quotes/daily", response_model=QuoteOut, tags=["Quotes"])
def get_daily_quote(_role: str = Depends(require_user)) -> QuoteOut:
    """Return today's quote (same quote for the entire day)."""
    quote = database.get_daily_quote()
    if quote is None:
        raise HTTPException(status_code=404, detail="No quotes available.")
    return QuoteOut(**quote)


@app.get("/v1/quotes", response_model=list[QuoteOut], tags=["Quotes"])
def list_quotes(_role: str = Depends(require_user)) -> list[QuoteOut]:
    """Return all quotes."""
    return [QuoteOut(**row) for row in database.list_quotes()]


@app.post(
    "/v1/quotes",
    response_model=QuoteOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Quotes"],
)
def create_quote(payload: QuoteCreate, role: str = Depends(require_admin)) -> QuoteOut:
    """Add a new quote (admin API key required)."""
    saved = database.add_quote(payload.text, payload.author, created_by=role)
    return QuoteOut(**saved)


@app.delete(
    "/v1/quotes/{quote_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Quotes"],
)
def remove_quote(quote_id: int, _role: str = Depends(require_admin)) -> None:
    """Delete a quote by id (admin API key required)."""
    deleted = database.delete_quote(quote_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Quote not found.")
