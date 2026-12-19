class HibernatorError(Exception):
    """Expected, user-facing Hibernator failure."""


class UnsupportedRoot(HibernatorError):
    pass


class ScanFailure(HibernatorError):
    def __init__(self, message: str, *, code: str = "SCAN_FAILED") -> None:
        super().__init__(message)
        self.code = code


class InvalidPlan(HibernatorError):
    pass


class ApplyRefused(HibernatorError):
    pass
