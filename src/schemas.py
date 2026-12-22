"""Input/output data models (schemas) with automatic validation."""

from pydantic import BaseModel, Field


class QuoteCreate(BaseModel):
    """Data required when creating a new quote."""

    text: str = Field(..., min_length=5, max_length=300, description="The quote text.")
    author: str = Field(..., min_length=2, max_length=100, description="Who said the quote.")


class QuoteOut(BaseModel):
    """Quote data returned to API clients."""

    id: int
    text: str
    author: str
    created_by: str
    created_at: str


class HealthOut(BaseModel):
    """Health check response."""

    status: str
    database: str


class ErrorDetail(BaseModel):
    """Consistent error structure used across all endpoints."""

    code: str
    message: str


class ErrorResponse(BaseModel):
    """Top-level wrapper for error responses."""

    error: ErrorDetail
