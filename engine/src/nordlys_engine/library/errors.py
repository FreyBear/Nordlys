"""Errors from the local library database."""


class LibrarySchemaError(Exception):
    """The SQLite file was written by a different schema version."""
