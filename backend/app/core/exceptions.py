class ResqGridError(Exception):
    """Base domain exception for RESQGRID AI."""

    def __init__(self, message: str, status_code: int = 400, code: str = "RESQGRID_ERROR"):
        self.message = message
        self.status_code = status_code
        self.code = code
        super().__init__(message)


class EntityNotFoundError(ResqGridError):
    def __init__(self, entity: str, identifier: str):
        super().__init__(f"{entity} '{identifier}' was not found.", status_code=404, code="NOT_FOUND")


class AuthorizationError(ResqGridError):
    def __init__(self, message: str = "Insufficient permissions for this action."):
        super().__init__(message, status_code=403, code="FORBIDDEN")


class AuthenticationError(ResqGridError):
    def __init__(self, message: str = "Authentication failed or token is invalid."):
        super().__init__(message, status_code=401, code="UNAUTHORIZED")


class InsufficientStockError(ResqGridError):
    def __init__(self, message: str):
        super().__init__(message, status_code=409, code="INSUFFICIENT_STOCK")


class ApprovalRequiredError(ResqGridError):
    def __init__(self, message: str):
        super().__init__(message, status_code=403, code="APPROVAL_REQUIRED")


class ValidationError(ResqGridError):
    def __init__(self, message: str):
        super().__init__(message, status_code=422, code="VALIDATION_ERROR")


class ExternalServiceError(ResqGridError):
    def __init__(self, service: str, detail: str):
        super().__init__(f"External service '{service}' failed: {detail}", status_code=502, code="EXTERNAL_SERVICE_ERROR")


class IdempotencyConflictError(ResqGridError):
    def __init__(self, key: str):
        super().__init__(f"Operation with idempotency key '{key}' is already processed or in progress.", status_code=409, code="IDEMPOTENCY_CONFLICT")
