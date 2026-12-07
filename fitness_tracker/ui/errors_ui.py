"""Turning exceptions into friendly feedback.

Every user action in the UI runs inside :func:`guarded`. When the action
belongs to a form, a :class:`~fitness_tracker.errors.ValidationError` is shown
*inline*, under the field it names, and the user's input stays where it is.
Other expected problems (:class:`~fitness_tracker.errors.AppError`, e.g. a
blocked delete) are shown in a message box with their own title; anything
unexpected is written to the log file and reported without crashing.
"""
from __future__ import annotations

import logging
import tkinter as tk
from collections.abc import Iterator
from contextlib import contextmanager
from tkinter import messagebox
from typing import TYPE_CHECKING

from ..errors import AppError

if TYPE_CHECKING:  # pragma: no cover
    from .components import FieldGroup

log = logging.getLogger(__name__)


def show_error(parent: tk.Misc | None, exc: BaseException) -> None:
    """Show an error message box for *exc*."""
    if isinstance(exc, AppError):
        messagebox.showerror(exc.title, exc.message, parent=parent)
        return
    log.error("Unexpected error", exc_info=(type(exc), exc, exc.__traceback__))
    messagebox.showerror(
        "Unexpected error",
        f"Something unexpected went wrong:\n\n{exc}\n\nYour data is safe. Details were written to the log file "
        "(logs/fitness_tracker.log).",
        parent=parent,
    )


class Outcome:
    """Result flag of a :func:`guarded` block (``ok`` is False if the block failed)."""

    def __init__(self) -> None:
        self.ok = True
        self.error: BaseException | None = None

    def __bool__(self) -> bool:
        return self.ok


@contextmanager
def guarded(parent: tk.Misc | None, form: FieldGroup | None = None) -> Iterator[Outcome]:
    """Run the ``with`` block; on error show the problem and skip the rest of the block.

    With *form*, input errors appear next to the field they concern instead of
    in a message box. Example::

        with guarded(self, self.fields) as outcome:
            entry = service.log_exercise(...)
            notify("Saved")          # skipped if log_exercise raised
        if outcome:                  # True only when the whole block succeeded
            refresh()
    """
    outcome = Outcome()
    if form is not None:
        form.clear()
    try:
        yield outcome
    except AppError as exc:
        outcome.ok = False
        outcome.error = exc
        log.info("User-facing error: %s", exc.message)
        if form is None or not form.show_error(exc):
            show_error(parent, exc)
    except Exception as exc:  # noqa: BLE001 - last line of defence for the UI
        outcome.ok = False
        outcome.error = exc
        show_error(parent, exc)


def confirm(parent: tk.Misc | None, title: str, message: str) -> bool:
    """Ask before a deletion; the question defaults to *No* and names exactly what will be removed."""
    return bool(messagebox.askyesno(title, message, icon="warning", default="no", parent=parent))
