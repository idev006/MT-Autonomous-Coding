"""Core rejection type: raised inside a transaction to roll it back and answer REJECTED with a safe error."""
from mtac.ports.messages import ErrorClass, ErrorInfo


class Rejected(Exception):
    def __init__(self, code, error_class, message):
        super().__init__(code)
        self.error = ErrorInfo(code, error_class, message)


def deny(message='Not allowed.'):
    return Rejected('auth.denied', ErrorClass.POLICY_DENIED, message)
