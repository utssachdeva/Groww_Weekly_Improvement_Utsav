from __future__ import annotations


class DeliverError(Exception):
    """Delivery payload could not be built; never hand a bad payload to MCP."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        details: dict | None = None,
    ) -> None:
        self.code = code
        self.details = details or {}
        super().__init__(message)
