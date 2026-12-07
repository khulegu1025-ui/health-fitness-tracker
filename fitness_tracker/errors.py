"""Application exception hierarchy.

Every error the user may see derives from :class:`AppError`. Its message is
written for people, not programmers, so the UI can show it directly in a dialog.
"""
from __future__ import annotations


class AppError(Exception):
    """Base class for errors whose message is safe to show to the user."""

    title = "Something went wrong"

    @property
    def message(self) -> str:
        return str(self)


class ValidationError(AppError):
    """User input is missing, malformed or outside the allowed range.

    ``field`` names the input the message is about (for example ``"Reps"``), so the
    interface can show the message right next to that field instead of in a pop-up.
    """

    title = "Please check your input"

    def __init__(self, message: str = "", *, field: str | None = None) -> None:
        super().__init__(message)
        self.field = field


class NotFoundError(AppError):
    """A record no longer exists (for example, it was deleted elsewhere)."""

    title = "Record not found"


class DataIntegrityError(AppError):
    """An action would break a data rule (for example, deleting a used exercise)."""

    title = "Action not allowed"


class DatabaseError(AppError):
    """The database could not be opened, read or written."""

    title = "Database problem"


class ExportError(AppError):
    """A report, backup or chart could not be written to disk."""

    title = "Could not save the file"
