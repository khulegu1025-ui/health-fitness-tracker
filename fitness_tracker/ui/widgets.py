"""Data widgets shared by the screens.

* :class:`DateField` - date entry with previous/next day buttons and a calendar picker
* :class:`DataTable` - ``ttk.Treeview`` with scrollbar, sortable columns, zebra rows and an empty state
* :class:`MonthGrid` - month calendar drawn on a ``tk.Canvas`` with coloured markers on days with records
* :class:`ChartCanvas` - embedded matplotlib chart with hover tooltips, a table view and an empty state
* input helpers: :func:`watch_number`, :func:`set_state`, :func:`readonly_combobox`

Layout and feedback components (cards, toasts, form fields ...) live in
:mod:`fitness_tracker.ui.components`; the most used ones are re-exported here.
"""
from __future__ import annotations

import calendar
import math
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from types import SimpleNamespace
import tkinter as tk
from tkinter import ttk

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.patches import Rectangle

from .. import charts
from ..charts import ChartData, HoverTarget
from ..config import EARLIEST_DATE
from ..models import DailyTotals
from ..validation import parse_optional_date
from . import theme
from .components import (  # noqa: F401 - re-exported for the views
    Card, EmptyState, GoalProgressRow, ScrollableFrame, StatCard, StatusBadge, StatusBar, Tooltip,
)
from .theme import C, px, space

DateGetter = Callable[[], date]
Command = Callable[[], object]


# --- Input helpers ---------------------------------------------------------------------------
def watch_number(var: tk.StringVar, widget: ttk.Entry | ttk.Spinbox, *, integer: bool = False) -> None:
    """Live check with ``trace_add``: the field turns red while its text is not a valid number.

    Blank is accepted here; required fields are checked when the form is saved,
    where the message appears under the field.
    """
    base = "TSpinbox" if isinstance(widget, ttk.Spinbox) else "TEntry"

    def check(*_args: object) -> None:
        text = var.get().strip()
        valid = True
        if text:
            try:
                number = float(text)
                valid = math.isfinite(number) and number >= 0 and (not integer or number == int(number))
            except ValueError:
                valid = False
        try:
            widget.configure(style=base if valid else f"Invalid.{base}")
        except tk.TclError:  # widget already destroyed
            pass

    var.trace_add("write", check)


def set_state(widgets: Iterable[tk.Misc], enabled: bool) -> None:
    """Enable or disable ttk widgets (read-only comboboxes stay read-only when enabled)."""
    for widget in widgets:
        if isinstance(widget, ttk.Combobox) and getattr(widget, "_readonly", False):
            widget.configure(state="readonly" if enabled else "disabled")
        else:
            widget.configure(state="normal" if enabled else "disabled")


def readonly_combobox(parent: tk.Misc, variable: tk.StringVar, values: Sequence[str], width: int = 18) -> ttk.Combobox:
    combo = ttk.Combobox(parent, textvariable=variable, values=list(values), state="readonly", width=width)
    combo._readonly = True  # type: ignore[attr-defined]
    return combo


# --- Date field --------------------------------------------------------------------------------
class DateField(ttk.Frame):
    """A date entry (YYYY-MM-DD) with previous/next day buttons and a pop-up calendar.

    The text is checked on every keystroke through ``StringVar.trace_add``; the
    field turns red while the text is not a valid date, and ``on_change`` is
    called whenever a new valid date is entered.
    """

    def __init__(
        self,
        parent: tk.Misc,
        *,
        initial: date | None = None,
        today_getter: DateGetter = date.today,
        on_change: Callable[[date | None], None] | None = None,
        allow_blank: bool = False,
        limit_to_today: bool = True,
        label: str = "Date",
        style: str = "Card.TFrame",
        width: int = 11,
        show_today_button: bool = False,
    ) -> None:
        super().__init__(parent, style=style)
        self._today = today_getter
        self._on_change = on_change
        self._allow_blank = allow_blank
        self._limit_to_today = limit_to_today
        self._label = label
        self.var = tk.StringVar(value=initial.isoformat() if initial else "")
        self._last: date | None = initial
        self._suspend = False

        self.prev_button = ttk.Button(self, text="‹", width=2, style="Icon.TButton", command=lambda: self.shift(-1),
                                      takefocus=False)
        self.entry = ttk.Entry(self, textvariable=self.var, width=width)
        self.next_button = ttk.Button(self, text="›", width=2, style="Icon.TButton", command=lambda: self.shift(1),
                                      takefocus=False)
        self.pick_button = ttk.Button(self, text="▾", width=2, style="Icon.TButton", command=self.pick,
                                      takefocus=False)
        Tooltip(self.prev_button, "Previous day (Down arrow in the field)")
        Tooltip(self.next_button, "Next day (Up arrow in the field)")
        Tooltip(self.pick_button, "Pick a date from a calendar")
        self.prev_button.grid(row=0, column=0, padx=(0, 2))
        self.entry.grid(row=0, column=1, sticky="ew")
        self.next_button.grid(row=0, column=2, padx=(2, 0))
        self.pick_button.grid(row=0, column=3, padx=(2, 0))
        if show_today_button:
            today_button = ttk.Button(self, text="Today", style="Small.TButton", takefocus=False,
                                      command=lambda: self.set(self._today()))
            today_button.grid(row=0, column=4, padx=(space("sm") - 2, 0))
            Tooltip(today_button, "Jump to today")
        self.columnconfigure(1, weight=1)
        self.var.trace_add("write", self._on_write)
        self.entry.bind("<Up>", lambda _e: self.shift(1))
        self.entry.bind("<Down>", lambda _e: self.shift(-1))

    # -- value access
    def _parse(self) -> date | None:
        """Return the date, ``None`` for allowed blank; raise ValidationError otherwise."""
        from ..errors import ValidationError

        value = parse_optional_date(self.var.get(), self._label)
        if value is None and not self._allow_blank:
            raise ValidationError(f"{self._label} is required (YYYY-MM-DD).", field=self._label)
        if value is not None and value < EARLIEST_DATE:
            raise ValidationError(f"{self._label} cannot be before {EARLIEST_DATE:%d %b %Y}.", field=self._label)
        if value is not None and self._limit_to_today and value > self._today():
            raise ValidationError(f"{self._label} cannot be in the future.", field=self._label)
        return value

    def get(self) -> date | None:
        """The entered date (``None`` only when blank is allowed). Raises ValidationError if invalid."""
        return self._parse()

    def set(self, value: date | None, *, notify: bool = True) -> None:
        self._suspend = not notify
        try:
            self.var.set(value.isoformat() if value else "")
        finally:
            self._suspend = False
        if not notify:
            self._last = value

    def is_valid(self) -> bool:
        try:
            self._parse()
        except Exception:
            return False
        return True

    def _on_write(self, *_args: object) -> None:
        valid = self.is_valid()
        self.entry.configure(style="TEntry" if valid else "Invalid.TEntry")
        if not valid or self._suspend:
            return
        value = self._parse()
        if value != self._last:
            self._last = value
            if self._on_change is not None:
                self._on_change(value)

    # -- buttons
    def shift(self, days: int) -> str:
        try:
            base = self._parse() or self._today()
        except Exception:
            base = self._today()
        target = base + timedelta(days=days)
        if self._limit_to_today:
            target = min(target, self._today())
        self.set(max(target, EARLIEST_DATE))
        return "break"

    def pick(self) -> None:
        from .dialogs import DatePickerDialog  # imported here to avoid a circular import

        try:
            current = self._parse() or self._today()
        except Exception:
            current = self._today()
        dialog = DatePickerDialog(self, initial=current, today=self._today(),
                                  max_date=self._today() if self._limit_to_today else None,
                                  allow_clear=self._allow_blank)
        result = dialog.show()
        if result is DatePickerDialog.CLEARED:
            self.set(None)
        elif result is not None:
            self.set(result)

    def set_enabled(self, enabled: bool) -> None:
        set_state((self.entry, self.prev_button, self.next_button, self.pick_button), enabled)


# --- Tables ------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Column:
    key: str
    heading: str
    width: int = 100
    anchor: str = "w"
    stretch: bool = False
    numeric: bool = False


_NUMBER = re.compile(r"[-+]?\d[\d,]*(?:\.\d+)?")


def _sort_key(text: str, numeric: bool) -> tuple[int, object]:
    if numeric:
        match = _NUMBER.search(text)
        if match:
            return (0, float(match.group().replace(",", "")))
        return (1, 0.0)
    return (0, text.casefold())


class DataTable(ttk.Frame):
    """A Treeview table with a scrollbar, click-to-sort headings, zebra rows and an empty state.

    When there are no rows an :class:`EmptyState` explains why and, if
    ``empty_action`` is given, offers the one thing to do next.
    """

    def __init__(
        self,
        parent: tk.Misc,
        columns: Sequence[Column],
        *,
        height: int = 8,
        empty_text: str = "Nothing to show yet.",
        empty_title: str | None = None,
        empty_icon: str = "info",
        empty_action: tuple[str, Command] | None = None,
        on_activate: Callable[[str], None] | None = None,
        style: str = "Card.TFrame",
    ) -> None:
        super().__init__(parent, style=style)
        self.columns = list(columns)
        self._numeric = {c.key: c.numeric for c in self.columns}
        self._headings = {c.key: c.heading for c in self.columns}
        self._sort: tuple[str, bool] | None = None
        self.tree = ttk.Treeview(self, columns=[c.key for c in self.columns], show="headings", height=height,
                                 selectmode="browse")
        for column in self.columns:
            self.tree.heading(column.key, text=column.heading, anchor=column.anchor,
                              command=lambda key=column.key: self.sort_by(key))
            self.tree.column(column.key, width=px(column.width), minwidth=px(40), anchor=column.anchor,
                             stretch=column.stretch)
        self.vbar = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=self._on_scroll)
        self.tree.grid(row=0, column=0, sticky="nsew")
        self.vbar.grid(row=0, column=1, sticky="ns")
        self.vbar.grid_remove()
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self.tree.tag_configure("odd", background=C.surface_alt)
        action_text, command = empty_action if empty_action else (None, None)
        # Tall tables get the full empty state with an icon; short ones only the text and button.
        self.empty = EmptyState(self, icon=empty_icon if height >= 7 else "", title=empty_title or "",
                                text=empty_text, action_text=action_text, command=command, wrap=340)
        if not empty_title:
            self.empty.title_label.pack_forget()
        if on_activate is not None:
            self.tree.bind("<Double-1>", lambda e: self._activate(on_activate, e))
            self.tree.bind("<Return>", lambda e: self._activate(on_activate, None))
        self._update_empty()

    def _on_scroll(self, first: str, last: str) -> None:
        """Show the scrollbar only while some rows are out of view."""
        self.vbar.set(first, last)
        if float(first) <= 0.0 and float(last) >= 1.0:
            self.vbar.grid_remove()
        else:
            self.vbar.grid()

    @property
    def empty_text(self) -> str:
        return str(self.empty.text_label.cget("text"))

    def set_empty_text(self, text: str, title: str | None = None) -> None:
        self.empty.set_text(title=title, text=text)

    def _activate(self, callback: Callable[[str], None], event: tk.Event | None) -> None:
        if event is not None and self.tree.identify_region(event.x, event.y) == "heading":
            return
        iid = self.selected()
        if iid is not None:
            callback(iid)

    def set_rows(self, rows: Iterable[tuple[str, Sequence[object]]], *, keep_selection: bool = True) -> None:
        """Replace all rows. Each row is ``(iid, values)``."""
        previous = self.selected() if keep_selection else None
        self.tree.delete(*self.tree.get_children())
        for iid, values in rows:
            self.tree.insert("", "end", iid=iid, values=["" if v is None else str(v) for v in values])
        if self._sort is not None:
            key, descending = self._sort
            self._apply_sort(key, descending)
        else:
            self._restripe()
        if previous is not None and self.tree.exists(previous):
            self.tree.selection_set(previous)
            self.tree.see(previous)
        self._update_empty()

    def _update_empty(self) -> None:
        if self.tree.get_children():
            self.empty.place_forget()
        else:
            # ``place`` puts the message on top of the empty table without disturbing the grid layout.
            self.empty.place(relx=0.5, rely=0.56, anchor="center")
            self.empty.lift()

    def empty_visible(self) -> bool:
        return bool(self.empty.winfo_manager())

    def _restripe(self) -> None:
        for index, iid in enumerate(self.tree.get_children()):
            self.tree.item(iid, tags=("odd",) if index % 2 else ())

    def sort_by(self, key: str) -> None:
        descending = bool(self._sort and self._sort[0] == key and not self._sort[1])
        self._sort = (key, descending)
        self._apply_sort(key, descending)

    def _apply_sort(self, key: str, descending: bool) -> None:
        numeric = self._numeric.get(key, False)
        rows = [(self.tree.set(iid, key), iid) for iid in self.tree.get_children()]
        rows.sort(key=lambda pair: _sort_key(pair[0], numeric), reverse=descending)
        for index, (_value, iid) in enumerate(rows):
            self.tree.move(iid, "", index)
        for column_key, heading in self._headings.items():
            arrow = (" ▼" if descending else " ▲") if column_key == key else ""
            self.tree.heading(column_key, text=heading + arrow)
        self._restripe()

    def selected(self) -> str | None:
        selection = self.tree.selection()
        return selection[0] if selection else None

    def select(self, iid: str) -> None:
        if self.tree.exists(iid):
            self.tree.selection_set(iid)
            self.tree.focus(iid)
            self.tree.see(iid)

    def clear_selection(self) -> None:
        self.tree.selection_remove(*self.tree.selection())

    def bind_select(self, callback: Callable[[str | None], None]) -> None:
        self.tree.bind("<<TreeviewSelect>>", lambda _e: callback(self.selected()), add="+")

    def row_count(self) -> int:
        return len(self.tree.get_children())

    def rows_in_view_order(self) -> list[list[str]]:
        """Values of every row in the current (sorted) order, for CSV export."""
        return [[self.tree.set(iid, c.key) for c in self.columns] for iid in self.tree.get_children()]


# --- Month calendar ---------------------------------------------------------------------------------
def _draw_marker(canvas: tk.Canvas, kind: str, x: float, y: float, size: float, ring: str) -> None:
    """Exercise = circle, meals = square, weight/notes = diamond: shape *and* colour carry the meaning."""
    if kind == "exercise":
        canvas.create_oval(x - size, y - size, x + size, y + size, fill=C.series_1, outline=ring, width=1.5)
    elif kind == "meals":
        canvas.create_rectangle(x - size, y - size, x + size, y + size, fill=C.series_2, outline=ring, width=1.5)
    else:
        canvas.create_polygon(x, y - size - 1, x + size + 1, y, x, y + size + 1, x - size - 1, y,
                              fill=C.neutral_mark, outline=ring, width=1.5)


class MonthGrid(tk.Canvas):
    """A month calendar drawn on a canvas.

    Days with records get small coloured markers: a dot for exercise, a square
    for meals and a diamond for weight or notes (shape *and* colour, so the
    meaning never depends on colour alone). Click selects a day; double-click or
    Enter "activates" it. Arrow keys move the selection; Page Up/Down change month.
    """

    def __init__(
        self,
        parent: tk.Misc,
        *,
        today_getter: DateGetter,
        on_select: Callable[[date], None] | None = None,
        on_activate: Callable[[date], None] | None = None,
        on_month_change: Callable[[int, int], None] | None = None,
        marker_provider: Callable[[int, int], dict[date, DailyTotals]] | None = None,
        max_date: date | None = None,
        compact: bool = False,
        notify_on_keys: bool = True,
        width: int = 560,
        height: int = 400,
    ) -> None:
        super().__init__(parent, bg=C.surface, highlightthickness=1, highlightbackground=C.surface,
                         highlightcolor=C.primary, bd=0, takefocus=1, width=px(width), height=px(height),
                         cursor="hand2")
        self._today = today_getter
        self._on_select = on_select
        self._on_activate = on_activate
        self._on_month_change = on_month_change
        self._marker_provider = marker_provider
        self.max_date = max_date
        self.compact = compact
        self._notify_on_keys = notify_on_keys
        today = today_getter()
        self.year, self.month = today.year, today.month
        self.selected: date | None = None
        self.markers: dict[date, DailyTotals] = {}
        self._hover: date | None = None
        self.bind("<Configure>", lambda _e: self.redraw())
        self.bind("<Button-1>", self._on_click)
        self.bind("<Double-Button-1>", self._on_double)
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", lambda _e: self._set_hover(None))
        for key, days in (("<Left>", -1), ("<Right>", 1), ("<Up>", -7), ("<Down>", 7)):
            self.bind(key, lambda _e, d=days: self._move(d))
        self.bind("<Return>", lambda _e: self._activate_selected())
        self.bind("<Prior>", lambda _e: self.change_month(-1))   # Page Up
        self.bind("<Next>", lambda _e: self.change_month(1))     # Page Down

    # -- navigation
    def show_month(self, year: int, month: int) -> None:
        self.year, self.month = year, month
        self.reload_markers()
        if self._on_month_change is not None:
            self._on_month_change(year, month)

    def change_month(self, delta: int) -> None:
        index = self.year * 12 + (self.month - 1) + delta
        self.show_month(index // 12, index % 12 + 1)

    def reload_markers(self) -> None:
        self.markers = self._marker_provider(self.year, self.month) if self._marker_provider else {}
        self.redraw()

    def select(self, day: date, *, notify: bool = True) -> None:
        if self.max_date is not None and day > self.max_date:
            return
        self.selected = day
        if (day.year, day.month) != (self.year, self.month):
            self.show_month(day.year, day.month)
        else:
            self.redraw()
        if notify and self._on_select is not None:
            self._on_select(day)

    def _move(self, days: int) -> str:
        base = self.selected or self._today()
        self.select(base + timedelta(days=days), notify=self._notify_on_keys)
        return "break"

    def _activate_selected(self) -> None:
        if self.selected is not None and self._on_activate is not None:
            self._on_activate(self.selected)

    # -- geometry
    def _days(self) -> list[date]:
        first = date(self.year, self.month, 1)
        start = first - timedelta(days=first.weekday())   # Monday on or before the 1st
        return [start + timedelta(days=i) for i in range(42)]

    def _layout(self) -> tuple[float, float, float]:
        width = max(self.winfo_width(), 7 * 20)
        height = max(self.winfo_height(), 120)
        header = px(22 if self.compact else 28)
        return width / 7, (height - header) / 6, header

    def _day_at(self, x: int, y: int) -> date | None:
        cell_w, cell_h, header = self._layout()
        if y < header:
            return None
        column = min(int(x // cell_w), 6)
        row = min(int((y - header) // cell_h), 5)
        return self._days()[row * 7 + column]

    # -- events
    def _on_click(self, event: tk.Event) -> None:
        self.focus_set()
        day = self._day_at(event.x, event.y)
        if day is not None:
            self.select(day)

    def _on_double(self, event: tk.Event) -> None:
        day = self._day_at(event.x, event.y)
        if day is not None and self._on_activate is not None and (self.max_date is None or day <= self.max_date):
            self._on_activate(day)

    def _on_motion(self, event: tk.Event) -> None:
        self._set_hover(self._day_at(event.x, event.y))

    def _set_hover(self, day: date | None) -> None:
        if day != self._hover:
            self._hover = day
            self.redraw()

    # -- drawing
    def redraw(self) -> None:
        self.delete("all")
        cell_w, cell_h, header = self._layout()
        today = self._today()
        for column, name in enumerate(calendar.day_abbr):
            self.create_text(column * cell_w + cell_w / 2, header / 2, text=name[:2] if self.compact else name,
                             fill=C.text_muted, font=theme.FONT_SMALL_BOLD)
        gap = px(2)
        pad = px(7)
        for index, day in enumerate(self._days()):
            row, column = divmod(index, 7)
            x0 = column * cell_w + gap
            y0 = header + row * cell_h + gap
            x1 = (column + 1) * cell_w - gap
            y1 = header + (row + 1) * cell_h - gap
            in_month = day.month == self.month
            disabled = self.max_date is not None and day > self.max_date
            selected = day == self.selected
            if selected:
                fill, outline = C.primary, C.primary
            elif day == self._hover and not disabled:
                fill, outline = C.accent_soft, C.accent_soft
            elif in_month and not self.compact:
                fill, outline = C.surface, C.border
            else:
                fill, outline = C.surface, C.surface
            self.create_rectangle(x0, y0, x1, y1, fill=fill, outline=outline)
            if day == today and not selected:
                self.create_rectangle(x0 + 1, y0 + 1, x1 - 1, y1 - 1, outline=C.primary, width=2)
            if selected:
                colour = C.text_on_primary
            elif disabled or not in_month:
                colour = C.text_disabled
            else:
                colour = C.text
            font = theme.FONT_SMALL_BOLD if day == today or selected else theme.FONT_SMALL
            if self.compact:
                self.create_text((x0 + x1) / 2, (y0 + y1) / 2, text=str(day.day), fill=colour, font=font)
            else:
                self.create_text(x0 + pad, y0 + pad - 2, text=str(day.day), fill=colour, font=font, anchor="nw")
            marker = self.markers.get(day)
            if marker is not None and not self.compact:
                self._draw_markers(marker, x0, y0, x1, y1, selected)

    def _draw_markers(self, totals: DailyTotals, x0: float, y0: float, x1: float, y1: float,
                      selected: bool) -> None:
        size = px(5)
        step = px(15)
        y = y1 - px(11)
        x = x0 + px(12)
        ring = C.text_on_primary if selected else C.surface
        kinds = []
        if totals.workouts:
            kinds.append("exercise")
        if totals.meals:
            kinds.append("meals")
        if totals.weight_kg is not None or totals.has_notes:
            kinds.append("other")
        for kind in kinds:
            _draw_marker(self, kind, x, y, size, ring)
            x += step
        # Calories burned go in the top-right corner, away from the markers, when the cell is wide enough.
        if totals.burned >= 1 and x1 - x0 > px(78):
            self.create_text(x1 - px(6), y0 + px(5), text=f"{totals.burned:,.0f} kcal", anchor="ne",
                             font=theme.FONT_SMALL, fill=C.text_on_primary if selected else C.text_muted)


def calendar_legend(parent: tk.Misc) -> ttk.Frame:
    """Legend explaining the calendar markers (shape + colour + text)."""
    frame = ttk.Frame(parent, style="Card.TFrame")
    for kind, text in (("exercise", "Exercise"), ("meals", "Meals"), ("other", "Weight or notes"),
                       ("today", "Today")):
        size = px(14)
        canvas = tk.Canvas(frame, width=size, height=size, bg=C.surface, highlightthickness=0, bd=0)
        if kind == "today":
            canvas.create_rectangle(2, 2, size - 2, size - 2, outline=C.primary, width=2)
        else:
            _draw_marker(canvas, kind, size / 2, size / 2, px(4), C.surface)
        canvas.pack(side="left")
        ttk.Label(frame, text=text, style="CardMuted.TLabel").pack(side="left", padx=(space("xs"), space("lg")))
    return frame


# --- Charts -----------------------------------------------------------------------------------------
class ChartCanvas(ttk.Frame):
    """Shows a :class:`ChartData` with hover tooltips, or the same numbers as a table.

    The figure is re-fitted to the widget whenever the widget is resized, so
    charts always fill the space they are given.
    """

    def __init__(self, parent: tk.Misc, *, style: str = "Card.TFrame", table_height: int = 12) -> None:
        super().__init__(parent, style=style)
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self.chart: ChartData | None = None
        self._canvas: FigureCanvasTkAgg | None = None
        self._table: DataTable | None = None
        self._empty: EmptyState | None = None
        self._table_height = table_height
        self._table_mode = False
        self._connections: list[int] = []
        self._tip = None
        self._crosshair = None
        self._hover_key: tuple[int, int] | None = None

    # -- public API
    def set_chart(self, chart: ChartData) -> None:
        self._dispose()
        self.chart = chart
        chart_palette = charts.palette()
        self._canvas = FigureCanvasTkAgg(chart.figure, master=self)
        widget = self._canvas.get_tk_widget()
        widget.configure(highlightthickness=0, bd=0, bg=chart_palette.surface)
        # On scaled displays matplotlib raises the figure DPI when the widget is first shown, without
        # resizing the figure to the space it actually got; re-fit it to the widget after every map.
        widget.bind("<Map>", lambda _e: self.after_idle(self._fit_to_widget), add="+")
        self._tip = chart.axes.annotate(
            "", xy=(0, 0), xytext=(12, 12), textcoords="offset points", fontsize=8.5,
            color=chart_palette.text_primary,
            bbox={"boxstyle": "round,pad=0.5", "fc": chart_palette.tooltip_bg, "ec": chart_palette.tooltip_border,
                  "lw": 0.8},
            zorder=20, visible=False, annotation_clip=False,
        )
        self._tip.set_in_layout(False)
        if any(not isinstance(t.artist, Rectangle) for t in chart.hover_targets):
            left, right = chart.axes.get_xlim()
            self._crosshair = chart.axes.axvline((left + right) / 2, color=chart_palette.baseline, linewidth=0.8,
                                                 zorder=1, visible=False)
            self._crosshair.set_in_layout(False)
        self._connections = [
            self._canvas.mpl_connect("motion_notify_event", self._on_motion),
            self._canvas.mpl_connect("figure_leave_event", lambda _e: self._hide_tip()),
        ]
        self._table = DataTable(self, [
            Column(f"c{i}", heading, width=150 if i == 0 else 120, anchor="w" if i == 0 else "e",
                   numeric=i > 0, stretch=True)
            for i, heading in enumerate(chart.table_headers)
        ], height=self._table_height, empty_text="No data in this range.")
        self._table.set_rows((str(i), row) for i, row in enumerate(chart.table_rows))
        self._canvas.draw()
        self._show_mode()

    def show_empty(self, *, icon: str, title: str, text: str, action_text: str | None = None,
                   command: Command | None = None) -> None:
        """Replace the chart with an explanation and one action (used when there is nothing to plot)."""
        self._dispose()
        self._empty = EmptyState(self, icon=icon, title=title, text=text, action_text=action_text,
                                 command=command)
        self._empty.grid(row=0, column=0)

    @property
    def showing_empty(self) -> bool:
        return self._empty is not None

    def set_table_mode(self, on: bool) -> None:
        self._table_mode = on
        self._show_mode()

    def _fit_to_widget(self) -> None:
        if self._canvas is None:
            return
        widget = self._canvas.get_tk_widget()
        try:
            width, height = widget.winfo_width(), widget.winfo_height()
        except tk.TclError:
            return
        if width > 1 and height > 1:
            self._canvas.resize(SimpleNamespace(width=width, height=height))

    # -- internals
    def _show_mode(self) -> None:
        if self._canvas is None or self._table is None:
            return
        widget = self._canvas.get_tk_widget()
        if self._table_mode:
            widget.grid_remove()
            self._table.grid(row=0, column=0, sticky="nsew")
        else:
            self._table.grid_remove()
            widget.grid(row=0, column=0, sticky="nsew")

    def _dispose(self) -> None:
        if self._canvas is not None:
            for cid in self._connections:
                self._canvas.mpl_disconnect(cid)
            self._canvas.get_tk_widget().destroy()
        if self._table is not None:
            self._table.destroy()
        if self._empty is not None:
            self._empty.destroy()
        self._canvas = None
        self._table = None
        self._empty = None
        self.chart = None
        self._connections = []
        self._tip = None
        self._crosshair = None
        self._hover_key = None

    def _hide_tip(self) -> None:
        if self._tip is not None and self._tip.get_visible():
            self._tip.set_visible(False)
            if self._crosshair is not None:
                self._crosshair.set_visible(False)
            self._hover_key = None
            if self._canvas is not None:
                self._canvas.draw_idle()

    def _find_target(self, event: object) -> tuple[tuple[int, int], str, float, float] | None:
        """Return (key, text, x, y) of the mark under the pointer.

        Bars respond to the whole column above them (a bigger hit target than the
        bar itself); lines respond to the point nearest the pointer horizontally.
        """
        assert self.chart is not None
        x_data = getattr(event, "xdata", None)
        if x_data is None:
            return None
        for index, target in enumerate(self.chart.hover_targets):
            artist = target.artist
            if isinstance(artist, Rectangle):
                left = artist.get_x()
                if left <= x_data <= left + artist.get_width():
                    return (index, 0), target.labels[0], left + artist.get_width() / 2, artist.get_height()
        for index, target in enumerate(self.chart.hover_targets):
            found = self._nearest_point(index, target, event)
            if found is not None:
                return found
        return None

    def _nearest_point(self, index: int, target: HoverTarget, event: object):  # type: ignore[no-untyped-def]
        artist = target.artist
        get_xydata = getattr(artist, "get_xydata", None)
        if get_xydata is None:
            return None
        points = get_xydata()
        if len(points) == 0:
            return None
        display = self.chart.axes.transData.transform(points)  # type: ignore[union-attr]
        distances = [abs(dx - event.x) for dx, _dy in display]  # type: ignore[attr-defined]
        best = min(range(len(distances)), key=distances.__getitem__)
        if distances[best] > 30:
            return None
        x, y = points[best]
        return (index, best), target.labels[best], float(x), float(y)

    def _on_motion(self, event: object) -> None:
        if self.chart is None or self._tip is None or getattr(event, "inaxes", None) is not self.chart.axes:
            self._hide_tip()
            return
        found = self._find_target(event)
        if found is None:
            self._hide_tip()
            return
        key, text, x, y = found
        if key == self._hover_key:
            return
        self._hover_key = key
        box = self.chart.axes.get_window_extent()
        x_px, y_px = self.chart.axes.transData.transform((x, y))
        right_side = x_px > box.x0 + box.width * 0.6
        top_side = y_px > box.y0 + box.height * 0.6
        self._tip.xy = (x, y)
        self._tip.set_text(text)
        self._tip.set_position((-12 if right_side else 12, -12 if top_side else 12))
        self._tip.set_horizontalalignment("right" if right_side else "left")
        self._tip.set_verticalalignment("top" if top_side else "bottom")
        self._tip.set_visible(True)
        if self._crosshair is not None:
            self._crosshair.set_xdata([x, x])
            self._crosshair.set_visible(True)
        assert self._canvas is not None
        self._canvas.draw_idle()
