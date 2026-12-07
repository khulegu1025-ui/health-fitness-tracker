"""Reusable building blocks shared by every screen.

Layout
    :class:`Card`, :class:`ScrollableFrame`, :class:`PageHeader`
Values
    :class:`StatCard`, :class:`StatusBadge`, :class:`GoalProgressRow`
Feedback
    :class:`StatusBar`, :class:`Toast`, :class:`EmptyState`, :class:`FormBanner`
Forms
    :class:`FormField`, :class:`FieldGroup` (labels, example hints and inline errors)
Help
    :class:`Tooltip`, :class:`InfoTip`
Buttons
    :func:`button`

All colours come from :data:`theme.C`, all sizes from the spacing tokens, so a
component looks right in both themes without any extra code.
"""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Iterable
from tkinter import ttk

from ..errors import AppError, ValidationError
from ..models import GoalProgress, GoalStatus
from . import theme
from .icons import Icon, IconTile
from .theme import C, SIZE, px, space

Command = Callable[[], object]


# --- Small helpers --------------------------------------------------------------------------------
def auto_wrap(label: tk.Misc, *, minimum: int = 160, margin: int = 2) -> None:
    """Re-wrap a label's text to the width it is given, so long text wraps instead of being clipped.

    The label must be packed or gridded so that it stretches horizontally.
    """
    def on_configure(event: tk.Event) -> None:
        width = max(px(minimum), event.width - margin)
        try:
            current = int(float(str(label.cget("wraplength")) or 0))
        except (ValueError, tk.TclError):
            current = 0
        if abs(current - width) > 4:
            label.configure(wraplength=width)

    label.bind("<Configure>", on_configure, add="+")


def button(parent: tk.Misc, text: str, command: Command | None = None, *, kind: str = "secondary",
           small: bool = False, tooltip: str | None = None, **options: object) -> ttk.Button:
    """A themed button. ``kind`` is ``primary``, ``secondary``, ``danger`` or ``ghost``."""
    styles = {
        ("primary", False): "Primary.TButton", ("primary", True): "SmallPrimary.TButton",
        ("danger", False): "Danger.TButton", ("danger", True): "SmallDanger.TButton",
        ("secondary", False): "TButton", ("secondary", True): "Small.TButton",
        ("ghost", False): "Ghost.TButton", ("ghost", True): "Ghost.TButton",
        ("ghost-page", False): "GhostPage.TButton", ("ghost-page", True): "GhostPage.TButton",
    }
    widget = ttk.Button(parent, text=text, command=command, style=styles[(kind, small)], **options)
    if tooltip:
        Tooltip(widget, tooltip)
    return widget


# --- Tooltips -------------------------------------------------------------------------------------
class Tooltip:
    """A small hint that appears when the pointer rests on a widget (and on keyboard focus for icons)."""

    def __init__(self, widget: tk.Misc, text: str, *, on_focus: bool = False) -> None:
        self.widget = widget
        self.text = text
        self._after: str | None = None
        self._window: tk.Toplevel | None = None
        widget._tooltip = self  # type: ignore[attr-defined]  # lets tests check that every icon has one
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self.hide, add="+")
        widget.bind("<ButtonPress>", self.hide, add="+")
        if on_focus:
            widget.bind("<FocusIn>", self._schedule, add="+")
            widget.bind("<FocusOut>", self.hide, add="+")

    def set_text(self, text: str) -> None:
        self.text = text

    def _schedule(self, _event: tk.Event | None = None) -> None:
        self._cancel()
        try:
            self._after = self.widget.after(theme.TOOLTIP_DELAY_MS, self.show)
        except tk.TclError:
            self._after = None

    def _cancel(self) -> None:
        if self._after is not None:
            try:
                self.widget.after_cancel(self._after)
            except tk.TclError:
                pass
            self._after = None

    def show(self) -> None:
        self._after = None
        if self._window is not None or not self.text:
            return
        try:
            if not self.widget.winfo_viewable():
                return
            window = tk.Toplevel(self.widget)
        except tk.TclError:
            return
        window.wm_overrideredirect(True)
        try:
            window.wm_attributes("-topmost", True)
        except tk.TclError:
            pass
        label = tk.Label(window, text=self.text, bg=C.toast_bg, fg=C.toast_text, font=theme.FONT_SMALL,
                         justify="left", wraplength=px(SIZE["tooltip_wrap"]), padx=space("sm"), pady=space("xs"))
        label.pack()
        window.update_idletasks()
        x = self.widget.winfo_rootx() + self.widget.winfo_width() // 2 - window.winfo_reqwidth() // 2
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + space("xs")
        screen_w, screen_h = window.winfo_screenwidth(), window.winfo_screenheight()
        x = max(space("xs"), min(x, screen_w - window.winfo_reqwidth() - space("xs")))
        if y + window.winfo_reqheight() > screen_h:
            y = self.widget.winfo_rooty() - window.winfo_reqheight() - space("xs")
        window.wm_geometry(f"+{x}+{y}")
        self._window = window

    def hide(self, _event: tk.Event | None = None) -> None:
        self._cancel()
        if self._window is not None:
            try:
                self._window.destroy()
            except tk.TclError:
                pass
            self._window = None


def tooltip_text(widget: tk.Misc) -> str | None:
    """The tooltip attached to *widget*, if any (used by tests)."""
    tip = getattr(widget, "_tooltip", None)
    return tip.text if tip is not None else None


class InfoTip(Icon):
    """A small (i) icon next to a label that explains a field when hovered or focused."""

    def __init__(self, parent: tk.Misc, text: str, *, background: str | None = None) -> None:
        super().__init__(parent, "info", size=14, colour=C.text_muted, background=background or C.surface)
        self.configure(takefocus=1, cursor="question_arrow")
        Tooltip(self, text, on_focus=True)


# --- Containers -----------------------------------------------------------------------------------
class Card(tk.Frame):
    """A surface panel with a thin border and an optional title row. Children go into ``card.body``."""

    def __init__(self, parent: tk.Misc, *, title: str | None = None, subtitle: str | None = None,
                 icon: str | None = None, padding: int | tuple[int, ...] | None = None) -> None:
        super().__init__(parent, bg=C.surface, highlightbackground=C.border, highlightcolor=C.border,
                         highlightthickness=1, bd=0)
        self.header: ttk.Frame | None = None
        self.actions: ttk.Frame | None = None
        self.title_label: ttk.Label | None = None
        self.subtitle_label: ttk.Label | None = None
        if title is not None:
            self.header = ttk.Frame(self, style="Card.TFrame",
                                    padding=(space("lg"), space("md"), space("lg"), 0))
            self.header.pack(fill="x")
            column = 0
            if icon:
                Icon(self.header, icon, size=18, colour=C.accent_text, background=C.surface).grid(
                    row=0, column=0, sticky="w", padx=(0, space("sm")))
                column = 1
            self.header.columnconfigure(column, weight=1)
            self.title_label = ttk.Label(self.header, text=title, style="CardTitle.TLabel")
            self.title_label.grid(row=0, column=column, sticky="w")
            if subtitle:
                self.subtitle_label = ttk.Label(self.header, text=subtitle, style="CardMuted.TLabel")
                self.subtitle_label.grid(row=1, column=0, columnspan=column + 1, sticky="w")
            self.actions = ttk.Frame(self.header, style="Card.TFrame")
            self.actions.grid(row=0, column=column + 1, rowspan=2, sticky="e")
        self.body = ttk.Frame(self, style="Card.TFrame", padding=space("lg") if padding is None else padding)
        self.body.pack(fill="both", expand=True)

    def set_title(self, text: str) -> None:
        if self.title_label is not None:
            self.title_label.configure(text=text)

    def set_subtitle(self, text: str) -> None:
        if self.subtitle_label is not None:
            self.subtitle_label.configure(text=text)


class ScrollableFrame(ttk.Frame):
    """A frame whose content (``self.inner``) scrolls vertically.

    The content always fills the visible width; below ``min_width`` it keeps that
    width and a horizontal scrollbar appears, so nothing is ever squeezed or clipped.
    """

    def __init__(self, parent: tk.Misc, *, min_width: int = 0, fill_height: bool = False,
                 background: str | None = None, inner_style: str = "TFrame", **kwargs: object) -> None:
        super().__init__(parent, **kwargs)
        self.min_width = px(min_width)
        self.fill_height = fill_height
        self.canvas = tk.Canvas(self, bg=background or C.app_bg, highlightthickness=0, bd=0)
        self.vbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.hbar = ttk.Scrollbar(self, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=self._on_yscroll, xscrollcommand=self.hbar.set)
        self.inner = ttk.Frame(self.canvas, style=inner_style)
        self._window = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.vbar.grid(row=0, column=1, sticky="ns")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self.inner.bind("<Configure>", self._on_inner_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        _install_wheel_dispatch(self.winfo_toplevel())

    def _on_yscroll(self, first: str, last: str) -> None:
        self.vbar.set(first, last)
        # The vertical scrollbar is only shown when there is something to scroll.
        if float(first) <= 0.0 and float(last) >= 1.0:
            self.vbar.grid_remove()
        else:
            self.vbar.grid()

    def _on_inner_configure(self, _event: tk.Event) -> None:
        self._sync()

    def _on_canvas_configure(self, _event: tk.Event) -> None:
        self._sync()

    def _sync(self) -> None:
        """Size the content: full visible width (at least ``min_width``); with ``fill_height`` it also
        stretches to the visible height, so tables can grow, and scrolls only when it does not fit."""
        visible_w, visible_h = self.canvas.winfo_width(), self.canvas.winfo_height()
        if visible_w <= 1:
            return
        width = max(visible_w, self.min_width)
        wanted_h = self.inner.winfo_reqheight()
        height = max(visible_h, wanted_h) if self.fill_height else 0
        self.canvas.itemconfigure(self._window, width=width, height=height)
        self.canvas.configure(scrollregion=(0, 0, width, height or wanted_h))
        if self.min_width and visible_w < self.min_width:
            self.hbar.grid(row=1, column=0, sticky="ew")
        else:
            self.hbar.grid_remove()
            self.canvas.xview_moveto(0)

    def can_scroll(self) -> bool:
        return self.inner.winfo_reqheight() > self.canvas.winfo_height()

    def scroll(self, units: int) -> None:
        if self.can_scroll():
            self.canvas.yview_scroll(units, "units")

    def scroll_to_top(self) -> None:
        self.canvas.yview_moveto(0)


_SELF_SCROLLING = (ttk.Treeview, tk.Text, tk.Listbox, ttk.Combobox, ttk.Spinbox)


def _install_wheel_dispatch(root: tk.Misc) -> None:
    """Route mouse-wheel events to the ScrollableFrame under the pointer (installed once per window)."""
    if getattr(root, "_wheel_dispatch_installed", False):
        return
    root._wheel_dispatch_installed = True  # type: ignore[attr-defined]

    def dispatch(event: tk.Event) -> None:
        widget = event.widget
        if not isinstance(widget, tk.Misc) or isinstance(widget, _SELF_SCROLLING):
            return
        if event.num == 4:
            units = -3
        elif event.num == 5:
            units = 3
        else:
            units = -3 if event.delta > 0 else 3
        while widget is not None:
            if isinstance(widget, ScrollableFrame):
                widget.scroll(units)
                return
            widget = widget.master

    root.bind_all("<MouseWheel>", dispatch, add="+")
    root.bind_all("<Button-4>", dispatch, add="+")   # Linux / X11
    root.bind_all("<Button-5>", dispatch, add="+")


class PageHeader(ttk.Frame):
    """Section icon, heading, a one-line purpose and the section's main actions on the right."""

    def __init__(self, parent: tk.Misc, *, title: str, purpose: str, icon: str | None = None) -> None:
        super().__init__(parent)
        column = 0
        self._icon_width = 0
        if icon:
            tile = IconTile(self, icon, size=SIZE["page_icon"], tile=44, background=C.app_bg)
            tile.grid(row=0, column=0, rowspan=2, sticky="w", padx=(0, space("md")))
            self._icon_width = px(44) + space("md")
            column = 1
        self.columnconfigure(column, weight=1)
        self.title_label = ttk.Label(self, text=title, style="Display.TLabel")
        self.title_label.grid(row=0, column=column, sticky="sw")
        self.purpose_label = ttk.Label(self, text=purpose, style="Purpose.TLabel", justify="left",
                                       wraplength=px(SIZE["text_wrap"]))
        self.purpose_label.grid(row=1, column=column, sticky="nw")
        self.actions = ttk.Frame(self)
        self.actions.grid(row=0, column=column + 1, rowspan=2, sticky="e", padx=(space("lg"), 0))
        self.bind("<Configure>", self._rewrap, add="+")

    def _rewrap(self, event: tk.Event) -> None:
        available = event.width - self._icon_width - self.actions.winfo_reqwidth() - space("lg")
        self.purpose_label.configure(wraplength=max(px(220), available))

    def set_purpose(self, text: str) -> None:
        self.purpose_label.configure(text=text)


# --- Values ---------------------------------------------------------------------------------------
class StatCard(Card):
    """A headline number: label (with icon), large value, caption and an optional goal progress bar."""

    def __init__(self, parent: tk.Misc, title: str, *, icon: str | None = None, tooltip: str | None = None,
                 with_progress: bool = False) -> None:
        super().__init__(parent, padding=(space("lg"), space("md"), space("lg"), space("md")))
        top = ttk.Frame(self.body, style="Card.TFrame")
        top.pack(fill="x")
        if icon:
            Icon(top, icon, size=16, colour=C.text_muted, background=C.surface).pack(
                side="left", padx=(0, space("xs") + 2))
        self.title_label = ttk.Label(top, text=title, style="CardMuted.TLabel")
        self.title_label.pack(side="left")
        if tooltip:
            InfoTip(top, tooltip).pack(side="right")
        self.value_label = ttk.Label(self.body, text="–", style="Stat.TLabel")
        self.value_label.pack(anchor="w", pady=(space("xs"), 0))
        self.caption_label = ttk.Label(self.body, text="", style="CardMuted.TLabel", justify="left",
                                       wraplength=px(200))
        self.caption_label.pack(anchor="w", fill="x")
        auto_wrap(self.caption_label, minimum=120)
        self.progress: ttk.Progressbar | None = None
        if with_progress:
            self.progress = ttk.Progressbar(self.body, maximum=100, value=0, mode="determinate",
                                            style="Muted.Horizontal.TProgressbar")
            self.progress.pack(fill="x", pady=(space("sm"), 0))

    def set(self, value: str, caption: str = "", *, fraction: float | None = None,
            status: GoalStatus | None = None) -> None:
        self.value_label.configure(text=value)
        self.caption_label.configure(text=caption)
        if self.progress is not None:
            if fraction is None:
                self.progress.configure(value=0, style="Muted.Horizontal.TProgressbar")
            else:
                style = theme.STATUS_BAR_STYLES[status or GoalStatus.ON_TRACK]
                self.progress.configure(value=max(0.0, min(100.0, fraction * 100)), style=style)


class StatusBadge(tk.Label):
    """Goal status shown as icon + text on a soft tint (never colour alone)."""

    def __init__(self, parent: tk.Misc, status: GoalStatus = GoalStatus.NO_DATA) -> None:
        super().__init__(parent, font=theme.FONT_SMALL_BOLD, padx=space("sm"), pady=2, bd=0)
        self.set_status(status)

    def set_status(self, status: GoalStatus) -> None:
        icon, background, foreground = theme.badge_colours(status)
        self.configure(text=f"{icon}  {status.label}", bg=background, fg=foreground)


class GoalProgressRow(ttk.Frame):
    """One goal: name, status badge, progress bar and a one-line explanation."""

    def __init__(self, parent: tk.Misc, progress: GoalProgress) -> None:
        super().__init__(parent, style="Card.TFrame", padding=(0, space("sm") - 2))
        self.columnconfigure(0, weight=1)
        goal = progress.goal
        ttk.Label(self, text=goal.goal_type.label, style="CardBold.TLabel").grid(row=0, column=0, sticky="w")
        StatusBadge(self, progress.status).grid(row=0, column=1, sticky="e")
        bar = ttk.Progressbar(self, maximum=100, value=round(min(progress.fraction, 1.0) * 100, 1),
                              mode="determinate", style=theme.STATUS_BAR_STYLES[progress.status])
        bar.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(space("sm") - 2, space("xs")))
        target = f"Target {goal.target_text}"
        if goal.end_date:
            target += f" by {goal.end_date:%d %b %Y}"
        detail = ttk.Label(self, text=f"{progress.detail}   ({target})", style="CardMuted.TLabel",
                           wraplength=px(420), justify="left")
        detail.grid(row=2, column=0, columnspan=2, sticky="ew")
        auto_wrap(detail)


# --- Feedback -------------------------------------------------------------------------------------
_KIND_ICONS = {"success": "check", "error": "error", "info": "info"}


class StatusBar(ttk.Frame):
    """Message line at the bottom of the window; messages clear themselves after a few seconds."""

    _STYLES = {"info": "StatusInfo.TLabel", "success": "StatusSuccess.TLabel", "error": "StatusError.TLabel"}
    _COLOURS = {"info": "text_muted", "success": "success_text", "error": "danger_text"}

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent, style="Status.TFrame", padding=(space("lg"), space("xs")))
        self.columnconfigure(1, weight=1)
        self.icon = Icon(self, "info", size=14, colour=C.text_muted, background=C.surface_sunken)
        self.icon.grid(row=0, column=0, padx=(0, space("xs") + 2))
        self.icon.grid_remove()
        self.message = ttk.Label(self, text="Ready", style="Status.TLabel")
        self.message.grid(row=0, column=1, sticky="w")
        self.right = ttk.Label(self, text="", style="Status.TLabel")
        self.right.grid(row=0, column=2, sticky="e")
        self._after_id: str | None = None

    def show(self, text: str, kind: str = "success", timeout_ms: int = 7000) -> None:
        kind = kind if kind in self._STYLES else "info"
        self.message.configure(text=text, style=self._STYLES[kind])
        self.icon.name = _KIND_ICONS[kind]
        self.icon.set_colours(getattr(C, self._COLOURS[kind]))
        self.icon.grid()
        if self._after_id is not None:
            self.after_cancel(self._after_id)
        self._after_id = self.after(timeout_ms, self.clear) if timeout_ms else None

    def clear(self) -> None:
        self._after_id = None
        self.icon.grid_remove()
        self.message.configure(text="Ready", style="Status.TLabel")

    def set_right(self, text: str) -> None:
        self.right.configure(text=text)


class Toast:
    """A non-blocking notification in the bottom-right corner of a window.

    It never takes focus, disappears by itself after :data:`theme.TOAST_MS`
    and can be dismissed with a click. A new toast replaces the current one.
    """

    _STRIPES = {"success": "success", "error": "danger", "info": "primary"}

    def __init__(self, host: tk.Misc, *, bottom_offset: int = 44) -> None:
        self.host = host
        self.bottom_offset = bottom_offset
        self.frame: tk.Frame | None = None
        self._after: str | None = None
        self.last_text = ""
        self.last_kind = ""

    @property
    def visible(self) -> bool:
        return self.frame is not None

    def show(self, text: str, kind: str = "success") -> None:
        kind = kind if kind in self._STRIPES else "info"
        self.hide()
        self.last_text, self.last_kind = text, kind
        frame = tk.Frame(self.host, bg=C.toast_bg, bd=0, highlightthickness=0, cursor="hand2")
        stripe = tk.Frame(frame, bg=getattr(C, self._STRIPES[kind]), width=px(4))
        stripe.pack(side="left", fill="y")
        icon = Icon(frame, _KIND_ICONS[kind], size=18, colour=C.toast_text, background=C.toast_bg)
        icon.pack(side="left", padx=(space("md"), space("sm")), pady=space("md"))
        label = tk.Label(frame, text=text, bg=C.toast_bg, fg=C.toast_text, font=theme.FONT_BODY, justify="left",
                         anchor="w", wraplength=px(SIZE["toast_width"]) - px(80))
        label.pack(side="left", fill="x", expand=True, pady=space("md"))
        close = tk.Label(frame, text="×", bg=C.toast_bg, fg=C.toast_text, font=theme.FONT_H2, padx=space("md"))
        close.pack(side="right", fill="y")
        Tooltip(close, "Dismiss")
        for widget in (frame, icon, label, close):
            widget.bind("<Button-1>", lambda _e: self.hide(), add="+")
        frame.place(relx=1.0, rely=1.0, x=-space("xl"), y=-px(self.bottom_offset), anchor="se")
        frame.lift()
        self.frame = frame
        self._after = self.host.after(theme.TOAST_MS, self.hide)

    def hide(self) -> None:
        if self._after is not None:
            try:
                self.host.after_cancel(self._after)
            except tk.TclError:
                pass
            self._after = None
        if self.frame is not None:
            try:
                self.frame.destroy()
            except tk.TclError:
                pass
            self.frame = None


class EmptyState(tk.Frame):
    """Shown instead of an empty list or chart: icon, what is missing, why, and one primary action."""

    def __init__(self, parent: tk.Misc, *, icon: str, title: str, text: str, action_text: str | None = None,
                 command: Command | None = None, background: str | None = None, wrap: int = 360) -> None:
        background = background or C.surface
        super().__init__(parent, bg=background, bd=0, highlightthickness=0)
        if icon:
            IconTile(self, icon, size=26, tile=SIZE["empty_icon"] + 8, background=background,
                     round_tile=True).pack(pady=(0, space("md")))
        self.title_label = tk.Label(self, text=title, bg=background, fg=C.text, font=theme.FONT_H2)
        self.title_label.pack()
        self.text_label = tk.Label(self, text=text, bg=background, fg=C.text_muted, font=theme.FONT_BODY,
                                   wraplength=px(wrap), justify="center")
        self.text_label.pack(pady=(space("xs"), 0))
        self.button: ttk.Button | None = None
        if action_text and command is not None:
            self.button = button(self, action_text, command, kind="primary")
            self.button.pack(pady=(space("lg"), 0))

    def set_text(self, title: str | None = None, text: str | None = None) -> None:
        if title is not None:
            self.title_label.configure(text=title)
        if text is not None:
            self.text_label.configure(text=text)


class FormBanner(tk.Frame):
    """A form-level error message (for problems that do not belong to a single field). Hidden by default."""

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent, bg=C.danger_soft, bd=0, highlightthickness=0)
        Icon(self, "error", size=16, colour=C.danger_text, background=C.danger_soft).pack(
            side="left", padx=(space("md"), space("sm")), pady=space("sm"))
        self.label = tk.Label(self, text="", bg=C.danger_soft, fg=C.danger_text, font=theme.FONT_SMALL_BOLD,
                              justify="left", anchor="w", wraplength=px(SIZE["text_wrap"]))
        self.label.pack(side="left", fill="x", expand=True, pady=space("sm"), padx=(0, space("md")))
        self._manager: str | None = None
        self._pack_info: dict[str, object] = {}

    def show(self, message: str) -> None:
        self.label.configure(text=message)
        if self.winfo_manager() == "" and self._manager == "grid":
            self.grid()
        elif self.winfo_manager() == "" and self._manager == "pack":
            self.pack(**self._pack_info)

    def hide(self) -> None:
        manager = self.winfo_manager()
        if manager == "grid":
            self._manager = "grid"
            self.grid_remove()
        elif manager == "pack":
            self._manager = "pack"
            self._pack_info = {k: v for k, v in self.pack_info().items() if k != "in"}
            self.pack_forget()

    @property
    def message(self) -> str:
        return str(self.label.cget("text")) if self.winfo_manager() else ""


# --- Form fields ----------------------------------------------------------------------------------
_INPUT_STYLES = ((ttk.Combobox, "TCombobox"), (ttk.Spinbox, "TSpinbox"), (ttk.Entry, "TEntry"))


def _style_target(widget: tk.Misc) -> tuple[tk.Misc, str] | None:
    """The ttk entry-like widget inside *widget* and its base style name."""
    target = getattr(widget, "entry", widget)
    for cls, style in _INPUT_STYLES:
        if isinstance(target, cls):
            return target, style
    return None


class FormField(ttk.Frame):
    """A label, an input and one message line underneath.

    The message line shows a short example (``Example: 2.5 for 2.5 km``) and is
    replaced by the error text, in red with an icon, when the value is rejected.
    The user's input is never cleared. ``keys`` are the names the service layer
    uses in :class:`ValidationError` for this input.
    """

    def __init__(self, parent: tk.Misc, label: str, build: Callable[[tk.Misc], tk.Misc], *, hint: str = "",
                 tooltip: str | None = None, required: bool = False, keys: Iterable[str] = (),
                 sticky: str = "w", wrap: int | None = None) -> None:
        super().__init__(parent, style="Card.TFrame")
        self.label_text = label
        self.keys = tuple(keys) or (label,)
        self.hint = hint
        self.error: str | None = None
        self.columnconfigure(0, weight=1)
        head = ttk.Frame(self, style="Card.TFrame")
        head.grid(row=0, column=0, sticky="w")
        self.label = ttk.Label(head, text=label + (" *" if required else ""), style="Field.TLabel")
        self.label.pack(side="left")
        if tooltip:
            InfoTip(head, tooltip).pack(side="left", padx=(space("xs"), 0))
        self.input = build(self)
        self.input.grid(row=1, column=0, sticky=sticky, pady=(space("xs"), 0))
        message_row = ttk.Frame(self, style="Card.TFrame")
        message_row.grid(row=2, column=0, sticky="ew", pady=(2, 0))
        self.error_icon = Icon(message_row, "error", size=12, colour=C.danger_text, background=C.surface)
        self.message = ttk.Label(message_row, text=hint, style="CardHint.TLabel", justify="left")
        self.message.pack(side="left", anchor="w")
        self._wrap = px(wrap) if wrap is not None else None
        self.message.configure(wraplength=self._wrap or px(200))
        if self._wrap is None:
            # Hints and errors wrap to the width the field is given, so they are never clipped and the form
            # never jumps sideways when an error appears.
            self.bind("<Configure>", self._fit_message, add="+")
        if not hint:
            message_row.grid_remove()
        self._message_row = message_row

    def _fit_message(self, event: tk.Event) -> None:
        """Re-wrap the hint when the layout squeezes or stretches the field.

        When the field is exactly as wide as it asks to be, its width comes from the hint itself, so nothing
        changes; re-wrapping then would shrink the hint a little on every pass.
        """
        if event.widget is not self:
            return
        requested = self.winfo_reqwidth()
        if abs(event.width - requested) <= 2:
            return
        width = max(event.width - px(18), px(120))
        if abs(int(float(str(self.message.cget("wraplength")) or 0)) - width) > 4:
            self.message.configure(wraplength=width)

    def watch(self, *variables: tk.Variable) -> FormField:
        """Clear the error as soon as the user edits one of these variables."""
        for var in variables:
            var.trace_add("write", lambda *_: self.clear_error() if self.error else None)
        return self

    def set_hint(self, text: str) -> None:
        self.hint = text
        if self.error is None:
            self.message.configure(text=text)
            if text:
                self._message_row.grid()
            else:
                self._message_row.grid_remove()

    def set_label(self, text: str) -> None:
        self.label.configure(text=text)

    def set_error(self, message: str) -> None:
        self.error = message
        self._message_row.grid()
        self.message.configure(text=message, style="CardError.TLabel")
        self.error_icon.pack(side="left", before=self.message, padx=(0, space("xs")))
        target = _style_target(self.input)
        if target is not None:
            widget, base = target
            try:
                widget.configure(style=f"Invalid.{base}")
            except tk.TclError:
                pass

    def clear_error(self) -> None:
        if self.error is None:
            return
        self.error = None
        self.error_icon.pack_forget()
        self.message.configure(text=self.hint, style="CardHint.TLabel")
        if not self.hint:
            self._message_row.grid_remove()
        target = _style_target(self.input)
        if target is not None:
            widget, base = target
            try:
                widget.configure(style=base)
            except tk.TclError:
                pass

    def focus_input(self) -> None:
        target = _style_target(self.input)
        widget = target[0] if target else self.input
        try:
            widget.focus_set()
            if isinstance(widget, ttk.Entry):
                widget.select_range(0, "end")
        except tk.TclError:
            pass


class FieldGroup:
    """The fields of one form. Routes a :class:`ValidationError` to the field it names.

    Matching is by exact name first, then by prefix (``"Target"`` matches
    ``"Target (kcal/day)"``). Errors that name no field go to the banner.
    """

    def __init__(self, banner: FormBanner | None = None) -> None:
        self.fields: list[FormField] = []
        self.banner = banner

    def add(self, field: FormField) -> FormField:
        self.fields.append(field)
        return field

    def find(self, name: str | None) -> FormField | None:
        if not name:
            return None
        wanted = name.casefold()
        for field in self.fields:
            if any(key.casefold() == wanted for key in field.keys):
                return field
        for field in self.fields:
            if any(key.casefold().startswith(wanted) or wanted.startswith(key.casefold()) for key in field.keys):
                return field
        return None

    def show_error(self, exc: AppError) -> bool:
        """Show *exc* next to its field (or in the banner); False if it could not be shown inline."""
        self.clear()
        if not isinstance(exc, ValidationError):
            return False
        field = self.find(exc.field)
        if field is not None:
            field.set_error(exc.message)
            field.focus_input()
            return True
        if self.banner is not None:
            self.banner.show(exc.message)
            return True
        return False

    def clear(self) -> None:
        for field in self.fields:
            field.clear_error()
        if self.banner is not None:
            self.banner.hide()

    def errors(self) -> dict[str, str]:
        """Field label -> error text for every field showing an error (used by tests)."""
        return {field.label_text: field.error for field in self.fields if field.error}
