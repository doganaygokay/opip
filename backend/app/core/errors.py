"""Errors that services raise and the API turns into responses."""


class NotFoundError(Exception):
    pass


class ConflictError(Exception):
    pass


class InvalidInputError(Exception):
    pass
