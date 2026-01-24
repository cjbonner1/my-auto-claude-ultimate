"""Authentication-related exceptions and utilities for Auto-Claude backend.

This module provides authentication error handling, particularly for OAuth
token expiration detection and graceful workflow pause.

Example usage:
    >>> from core.auth import OAuthExpiredError
    >>> try:
    ...     # API call that returns 401
    ...     raise OAuthExpiredError("OAuth token expired", status_code=401)
    ... except OAuthExpiredError as e:
    ...     print(f"Please run /login to re-authenticate: {e}")
"""

from __future__ import annotations


class OAuthExpiredError(Exception):
    """Exception raised when OAuth token has expired or is invalid.

    This exception is raised when the Claude API returns a 401 Unauthorized
    response, indicating that the OAuth token needs to be refreshed.

    The workflow should catch this exception and pause gracefully, showing
    the user instructions to re-authenticate via /login.

    Attributes:
        message: Human-readable error message
        status_code: HTTP status code (typically 401)
        original_error: Optional original exception that triggered this

    Example:
        >>> raise OAuthExpiredError("Token expired", status_code=401)
        >>> raise OAuthExpiredError(
        ...     "Authentication failed",
        ...     status_code=401,
        ...     original_error=http_error
        ... )
    """

    def __init__(
        self,
        message: str = "OAuth token has expired. Please run /login to re-authenticate.",
        status_code: int = 401,
        original_error: Exception | None = None,
    ) -> None:
        """Initialize OAuthExpiredError.

        Args:
            message: Human-readable error message explaining the auth failure
            status_code: HTTP status code that triggered the error (default: 401)
            original_error: Optional original exception for debugging
        """
        self.message = message
        self.status_code = status_code
        self.original_error = original_error
        super().__init__(self.message)

    def __str__(self) -> str:
        """Return string representation of the error."""
        return self.message

    def __repr__(self) -> str:
        """Return detailed representation of the error."""
        return (
            f"OAuthExpiredError("
            f"message={self.message!r}, "
            f"status_code={self.status_code}, "
            f"original_error={self.original_error!r})"
        )


def is_oauth_error(status_code: int) -> bool:
    """Check if an HTTP status code indicates an OAuth authentication error.

    Args:
        status_code: The HTTP status code to check

    Returns:
        True if the status code indicates an authentication error (401)
    """
    return status_code == 401


def create_oauth_error_from_response(
    status_code: int,
    response_body: str | dict | None = None,
    original_error: Exception | None = None,
) -> OAuthExpiredError:
    """Create an OAuthExpiredError from an HTTP response.

    This factory function creates an appropriate OAuthExpiredError based on
    the HTTP response details.

    Args:
        status_code: The HTTP status code (should be 401)
        response_body: Optional response body for additional context
        original_error: Optional original exception

    Returns:
        OAuthExpiredError with appropriate message
    """
    if response_body:
        if isinstance(response_body, dict):
            detail = response_body.get("detail", response_body.get("message", ""))
        else:
            detail = str(response_body)[:200]  # Truncate long messages

        message = (
            f"OAuth authentication failed (HTTP {status_code}): {detail}. "
            "Please run /login to re-authenticate."
        )
    else:
        message = (
            f"OAuth authentication failed (HTTP {status_code}). "
            "Please run /login to re-authenticate."
        )

    return OAuthExpiredError(
        message=message,
        status_code=status_code,
        original_error=original_error,
    )


# Export key classes and functions
__all__ = [
    "OAuthExpiredError",
    "is_oauth_error",
    "create_oauth_error_from_response",
]
