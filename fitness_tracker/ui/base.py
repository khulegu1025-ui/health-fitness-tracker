"""Base class shared by the ten sections."""
from __future__ import annotations

import tkinter as tk
from contextlib import AbstractContextManager
from pathlib import Path
from tkinter import filedialog, ttk
from typing import TYPE_CHECKING

from ..config import EXPORT_DIR
from ..services import TrackerService
from .components import FieldGroup, PageHeader, ScrollableFrame, button
from .errors_ui import Outcome, confirm, guarded
from .theme import space

if TYPE_CHECKING:  # pragma: no cover
    from .app import App


class BaseView(ttk.Frame):
    """A section: icon, heading, one-line purpose, its main action(s) and a scrollable content area.

    Subclasses set ``title``, ``purpose`` and ``icon``, implement :meth:`build`
    (create widgets once) and :meth:`refresh` (reload data). The main window
    calls :meth:`on_show` every time the section is opened, so what you see is
    always up to date. Every section has one primary action, added with
    :meth:`add_action`; Ctrl+N runs :meth:`new_entry`.
    """

    title = ""
    purpose = ""
    icon = "dashboard"
    #: The content keeps at least this width; narrower windows get a horizontal scrollbar instead of clipping.
    min_content_width = 720

    def __init__(self, parent: tk.Misc, app: App) -> None:
        super().__init__(parent, padding=(space("xl"), space("lg") + space("xs"), space("xl"), space("sm")))
        self.app = app
        self.service: TrackerService = app.service
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        self.header = PageHeader(self, title=self.title, purpose=self.purpose, icon=self.icon)
        self.header.grid(row=0, column=0, sticky="ew", pady=(0, space("lg")))
        self.header_actions = self.header.actions
        self.primary_button: ttk.Button | None = None

        self.scroller = ScrollableFrame(self, min_width=self.min_content_width, fill_height=True)
        self.scroller.grid(row=1, column=0, sticky="nsew")
        self.content = self.scroller.inner
        self.build()

    # -- to implement in subclasses
    def build(self) -> None:
        raise NotImplementedError

    def refresh(self) -> None:
        """Reload everything shown in the section from the database."""

    def on_show(self, **kwargs: object) -> None:
        """Called whenever the section is displayed (keyword arguments come from ``App.show_view``)."""
        self.refresh()

    def new_entry(self) -> None:
        """Ctrl+N: start a new record. By default this opens Log Activity with the exercise form."""
        self.app.show_view("log", focus="exercise")

    # -- helpers
    def add_action(self, text: str, command: object, *, kind: str = "secondary",
                   tooltip: str | None = None) -> ttk.Button:
        """Add a header button. Buttons are placed right to left: add the primary action first."""
        widget = button(self.header_actions, text, command, kind=kind, tooltip=tooltip)  # type: ignore[arg-type]
        widget.pack(side="right", padx=(space("sm"), 0))
        if kind == "primary" and self.primary_button is None:
            self.primary_button = widget
        return widget

    def guarded(self, form: FieldGroup | None = None) -> AbstractContextManager[Outcome]:
        """``with self.guarded(): ...`` shows a friendly message (inline for *form*) if the block raises."""
        return guarded(self, form)

    def confirm(self, title: str, message: str) -> bool:
        return confirm(self, title, message)

    def notify(self, text: str, kind: str = "success") -> None:
        """Feedback after save, edit and delete: a toast that fades by itself plus the status bar."""
        self.app.notify(text, kind)

    status = notify  # older name, kept for the export helpers

    def data_changed(self) -> None:
        """Tell the main window that records changed (updates the sidebar summary)."""
        self.app.on_data_changed()

    def ask_save_path(self, title: str, default_name: str, extension: str, description: str) -> Path | None:
        """Show a Save As dialog that starts in the ``exports`` folder."""
        EXPORT_DIR.mkdir(parents=True, exist_ok=True)
        filename = filedialog.asksaveasfilename(
            parent=self, title=title, initialdir=str(EXPORT_DIR), initialfile=default_name,
            defaultextension=extension, filetypes=[(description, f"*{extension}"), ("All files", "*.*")],
        )
        return Path(filename) if filename else None
