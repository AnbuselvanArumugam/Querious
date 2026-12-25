"""One error type for the whole API: what went wrong, and what to do next."""


class AppError(Exception):
    def __init__(self, code: str, message: str, next_step: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.next_step = next_step
        self.status = status

    def __reduce__(self):  # lets the error travel between processes intact
        return AppError, (self.code, self.message, self.next_step, self.status)

    def as_dict(self) -> dict:
        return {
            "error": {
                "code": self.code,
                "message": self.message,
                "next_step": self.next_step,
            }
        }
