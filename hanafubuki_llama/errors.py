"""Domain error values shared by the catalogue and v2 adapter."""

INVALID_PARAMS = -32602
REQUEST_FAILED = -32003


class RpcError(ValueError):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code
