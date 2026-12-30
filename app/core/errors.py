"""Application errors safe to report without exposing provider credentials."""


class PromoBotError(Exception):
    """Base error carrying a stable code for logs and API responses."""

    def __init__(self, code: str, message: str, *, retryable: bool = False):
        super().__init__(message)
        self.code = code
        self.retryable = retryable


class IntegrationError(PromoBotError):
    """A provider request failed; details are deliberately kept out of the message."""

    def __init__(self, provider: str, operation: str, *, retryable: bool = False,
                 code: str | None = None):
        super().__init__(
            code or f"{provider}_integration_error",
            f"{provider} {operation} failed",
            retryable=retryable,
        )
        self.provider = provider
        self.operation = operation
