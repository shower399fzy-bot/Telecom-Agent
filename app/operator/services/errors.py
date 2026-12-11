"""模拟运营商业务异常。"""


class LineNotFoundError(Exception):
    pass


class AccountNotFoundError(Exception):
    pass


class AccountAlreadyExistsError(Exception):
    pass


class OperationNotFoundError(Exception):
    pass


class IdempotencyConflictError(Exception):
    pass

class OrderNotFoundError(Exception):
    pass


class PackageNotFoundError(Exception):
    pass


class PackageChangeConflictError(Exception):
    pass
