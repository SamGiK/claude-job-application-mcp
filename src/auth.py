import os
import secrets


def verify_token(provided_token: str | None) -> bool:
    """Check whether a request has the correct access token."""

    expected_token = os.getenv("MCP_ACCESS_TOKEN")

    if not expected_token or not provided_token:
        return False

    return secrets.compare_digest(
        provided_token,
        expected_token
    )
