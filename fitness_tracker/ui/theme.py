"""Design tokens and ttk styles: the single source of every colour, font, spacing and size.

Widgets never hard-code a colour or a pixel size. They read

* colours from :data:`C` (the active :class:`Palette`, light or dark),
* fonts by name (``FONT_BODY``, ``FONT_DISPLAY`` ...),
* spacing from :data:`SPACE` (an 8-pixel grid) and sizes from :data:`SIZE`,

and pass pixel values through :func:`px`, so everything scales with the screen DPI.
:func:`apply_theme` creates the fonts and configures every ttk style; calling it again
with the other mode switches the whole application between light and dark.

Every text colour pair in both palettes meets WCAG AA (4.5:1); ``tests/test_theme.py``
checks this with :func:`contrast_ratio`.
"""
from __future__ import annotations

import tkinter as tk
from dataclasses import dataclass, fields
from tkinter import font as tkfont
from tkinter import ttk

from .. import charts
from ..models import GoalStatus


# --- Colour palettes ------------------------------------------------------------------------
@dataclass(frozen=True)
class Palette:
    """All colours of one theme. Names describe the role, not the colour."""

    name: str
    # Sidebar (dark in both themes)
    sidebar_bg: str
    sidebar_hover: str
    sidebar_active: str
    sidebar_text: str
    sidebar_text_active: str
    sidebar_muted: str
    sidebar_accent: str
    # Surfaces
    app_bg: str
    surface: str
    surface_alt: str
    surface_sunken: str
    border: str
    border_strong: str      # outlines of inputs and buttons: at least 3:1 against the card (WCAG 1.4.11)
    focus: str              # keyboard focus ring: at least 3:1 against inputs and cards
    # Text
    text: str
    text_muted: str
    text_disabled: str
    text_on_primary: str
    # Primary action / accent
    primary: str
    primary_hover: str
    primary_pressed: str
    primary_disabled: str
    accent_text: str
    accent_soft: str
    accent_soft_text: str
    # Semantic colours: a strong fill, readable text and a soft background tint each
    success: str
    success_text: str
    success_soft: str
    warning: str
    warning_text: str
    warning_soft: str
    danger: str
    danger_hover: str
    danger_pressed: str
    danger_text: str
    danger_soft: str
    neutral_soft: str
    neutral_text: str
    # Inputs
    input_bg: str
    input_disabled: str
    invalid_bg: str
    # Toast notifications
    toast_bg: str
    toast_text: str
    # Charts and calendar markers
    series_1: str
    series_2: str
    neutral_mark: str
    chart_surface: str
    chart_grid: str
    chart_baseline: str
    chart_text: str
    chart_text_muted: str
    trough: str
    muted_bar: str


LIGHT = Palette(
    name="light",
    sidebar_bg="#17202c", sidebar_hover="#1f2b3a", sidebar_active="#26364b", sidebar_text="#c9d1dc",
    sidebar_text_active="#ffffff", sidebar_muted="#8f9bab", sidebar_accent="#7db4f5",
    app_bg="#f4f6f9", surface="#ffffff", surface_alt="#f7f9fb", surface_sunken="#eef1f5", border="#e1e6ec",
    border_strong="#858e9b", focus="#1b66c9",
    text="#1a2230", text_muted="#566275", text_disabled="#9aa3ae", text_on_primary="#ffffff",
    primary="#1b66c9", primary_hover="#1759b0", primary_pressed="#134a93", primary_disabled="#a9c3e8",
    accent_text="#1b66c9", accent_soft="#e8f1fc", accent_soft_text="#1b5fae",
    success="#0aac23", success_text="#0b6b1c", success_soft="#e3f6e6",
    warning="#fbb315", warning_text="#7a5300", warning_soft="#fff4d6",
    danger="#c62828", danger_hover="#ad2020", danger_pressed="#931a1a", danger_text="#b42324", danger_soft="#fdecec",
    neutral_soft="#eef0f3", neutral_text="#4f5661",
    input_bg="#ffffff", input_disabled="#f0f2f5", invalid_bg="#fdecec",
    toast_bg="#1a2230", toast_text="#ffffff",
    series_1="#257de0", series_2="#f47230", neutral_mark="#8a939e", chart_surface="#ffffff", chart_grid="#e7e7e7",
    chart_baseline="#c2c2c2", chart_text="#1a2230", chart_text_muted="#566275", trough="#e7eaee", muted_bar="#b8bec6",
)

DARK = Palette(
    name="dark",
    sidebar_bg="#0f141c", sidebar_hover="#18202b", sidebar_active="#222d3b", sidebar_text="#c9d1dc",
    sidebar_text_active="#ffffff", sidebar_muted="#8f9bab", sidebar_accent="#7db4f5",
    app_bg="#151b24", surface="#1d2530", surface_alt="#222b37", surface_sunken="#11161e", border="#2c3644",
    border_strong="#6b7788", focus="#7db4f5",
    text="#e6ebf1", text_muted="#a6b0bd", text_disabled="#6b7684", text_on_primary="#ffffff",
    primary="#2568c8", primary_hover="#2c71d2", primary_pressed="#1d58ab", primary_disabled="#2b405e",
    accent_text="#7db4f5", accent_soft="#1b2c44", accent_soft_text="#9cc8ff",
    success="#2fbf4a", success_text="#7ee08f", success_soft="#183323",
    warning="#f2b33d", warning_text="#ffd27a", warning_soft="#3a2e12",
    danger="#c62828", danger_hover="#d63a3a", danger_pressed="#a82020", danger_text="#ff8a80", danger_soft="#3d1f22",
    neutral_soft="#2a3442", neutral_text="#c3cbd6",
    input_bg="#151b24", input_disabled="#1a212b", invalid_bg="#3d1f22",
    toast_bg="#e6ebf1", toast_text="#151b24",
    series_1="#4b94ea", series_2="#f47230", neutral_mark="#97a1ad", chart_surface="#1d2530", chart_grid="#2c3644",
    chart_baseline="#4a5666", chart_text="#e6ebf1", chart_text_muted="#a6b0bd", trough="#2c3644",
    muted_bar="#55606e",
)

PALETTES = {"light": LIGHT, "dark": DARK}


class _Current:
    """Attribute access to the active palette (``C.primary``); switched by :func:`apply_theme`."""

    palette: Palette = LIGHT

    def __getattr__(self, name: str) -> str:
        return getattr(self.palette, name)


C = _Current()


def text_pairs(palette: Palette) -> list[tuple[str, str, str]]:
    """(description, foreground, background) of every text colour combination the UI uses."""
    p = palette
    pairs = [
        ("body text on page", p.text, p.app_bg), ("body text on card", p.text, p.surface),
        ("muted text on page", p.text_muted, p.app_bg), ("muted text on card", p.text_muted, p.surface),
        ("muted text on zebra row", p.text_muted, p.surface_alt),
        ("muted text on status bar", p.text_muted, p.surface_sunken),
        ("text in input", p.text, p.input_bg), ("primary button label", p.text_on_primary, p.primary),
        ("primary button hover", p.text_on_primary, p.primary_hover),
        ("danger button label", p.danger_text, p.surface), ("danger button hover", p.danger_text, p.danger_soft),
        ("link text on card", p.accent_text, p.surface),
        ("link text on page", p.accent_text, p.app_bg), ("selected row", p.accent_soft_text, p.accent_soft),
        ("text on selected row", p.text, p.accent_soft),
        ("error message", p.danger_text, p.surface), ("error in invalid field", p.text, p.invalid_bg),
        ("success badge", p.success_text, p.success_soft), ("warning badge", p.warning_text, p.warning_soft),
        ("danger badge", p.danger_text, p.danger_soft), ("neutral badge", p.neutral_text, p.neutral_soft),
        ("toast", p.toast_text, p.toast_bg), ("sidebar item", p.sidebar_text, p.sidebar_bg),
        ("sidebar shortcut", p.sidebar_muted, p.sidebar_bg), ("active sidebar item", p.sidebar_text_active,
                                                              p.sidebar_active),
        ("hovered sidebar item", p.sidebar_text_active, p.sidebar_hover),
        ("chart text", p.chart_text, p.chart_surface), ("chart axis labels", p.chart_text_muted, p.chart_surface),
    ]
    return pairs


def component_pairs(palette: Palette) -> list[tuple[str, str, str]]:
    """(description, colour, background) of outlines and indicators that must reach 3:1 (WCAG 1.4.11)."""
    p = palette
    return [
        ("input outline on card", p.border_strong, p.surface),
        ("input outline inside the field", p.border_strong, p.input_bg),
        ("button outline on page", p.border_strong, p.app_bg),
        ("focus ring on card", p.focus, p.surface), ("focus ring in input", p.focus, p.input_bg),
        ("invalid field outline", p.danger_text, p.invalid_bg),
        ("danger button outline", p.danger_text, p.surface),
        ("progress bar on track", p.primary, p.trough) if p.name == "light" else
        ("progress bar on track", p.series_1, p.trough),
        ("brand mark on sidebar", p.sidebar_accent, p.sidebar_bg),
        ("active item strip on sidebar", p.sidebar_accent, p.sidebar_active),
    ]


def _luminance(colour: str) -> float:
    value = colour.lstrip("#")
    channels = [int(value[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast_ratio(foreground: str, background: str) -> float:
    """WCAG 2 contrast ratio between two ``#rrggbb`` colours (1.0 to 21.0)."""
    light, dark = sorted((_luminance(foreground), _luminance(background)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


# --- Spacing, radii and sizes (logical pixels at 96 DPI; pass through px()) ----------------------
SPACE = {"xs": 4, "sm": 8, "md": 12, "lg": 16, "xl": 24, "xxl": 32}
RADIUS = {"sm": 4, "md": 8, "lg": 12, "pill": 999}
SIZE = {
    "sidebar_width": 232,
    "nav_icon": 18,
    "page_icon": 24,
    "empty_icon": 44,
    "progress_thickness": 8,
    "min_width": 1024,
    "min_height": 700,
    "start_width": 1360,
    "start_height": 860,
    "toast_width": 360,
    "tooltip_wrap": 280,
    "hint_wrap": 300,
    "text_wrap": 520,
}
TOAST_MS = 3500
TOOLTIP_DELAY_MS = 450

# Screen scaling: fonts are given in points and scale automatically; pixel sizes go through px().
SCALE = 1.0


def px(value: float) -> int:
    """Convert a size designed for a 96-DPI screen into pixels for this screen."""
    return int(round(value * SCALE))


def space(name: str) -> int:
    """A spacing token in screen pixels, e.g. ``space("lg")``."""
    return px(SPACE[name])


# --- Fonts ------------------------------------------------------------------------------------
FONT_DISPLAY = "AppDisplay"        # page titles
FONT_H2 = "AppH2"                  # card and dialog titles
FONT_BODY = "AppBody"
FONT_BODY_BOLD = "AppBodyBold"
FONT_SMALL = "AppSmall"            # hints, captions, table headings
FONT_SMALL_BOLD = "AppSmallBold"
FONT_STAT = "AppStat"              # big numbers on cards
FONT_PREVIEW = "AppPreview"        # live calorie estimate
FONT_MONO = "AppMono"
FONT_BRAND = "AppBrand"
FONT_BUTTON = "AppButton"

# Type scale in points: caption 9 · body 10 · card title 12 · preview 14 · stat 18 · page title 20
TYPE_SCALE = {
    FONT_DISPLAY: ("display", 20, "normal"),
    FONT_H2: ("display", 12, "normal"),
    FONT_BODY: ("body", 10, "normal"),
    FONT_BODY_BOLD: ("display", 10, "normal"),
    FONT_SMALL: ("body", 9, "normal"),
    FONT_SMALL_BOLD: ("display", 9, "normal"),
    FONT_STAT: ("display", 18, "normal"),
    FONT_PREVIEW: ("display", 14, "normal"),
    FONT_MONO: ("mono", 10, "normal"),
    FONT_BRAND: ("display", 13, "normal"),
    FONT_BUTTON: ("display", 10, "normal"),
}


def _pick_family(available: set[str], candidates: tuple[str, ...]) -> str | None:
    for name in candidates:
        if name.lower() in available:
            return name
    return None


def _create_fonts(root: tk.Misc) -> dict[str, tkfont.Font]:
    available = {name.lower() for name in tkfont.families(root)}
    body = _pick_family(available, ("Segoe UI", "SF Pro Text", "Helvetica Neue", "Ubuntu", "Cantarell",
                                    "DejaVu Sans")) or tkfont.nametofont("TkDefaultFont", root=root).actual("family")
    # Segoe UI Semibold is the display face on Windows; elsewhere the body font in bold is used.
    semibold = _pick_family(available, ("Segoe UI Semibold", "SF Pro Display Semibold"))
    mono = _pick_family(available, ("Consolas", "Cascadia Mono", "Menlo", "DejaVu Sans Mono", "Courier New")) \
        or tkfont.nametofont("TkFixedFont", root=root).actual("family")
    fonts: dict[str, tkfont.Font] = {}
    for name, (role, size, _weight) in TYPE_SCALE.items():
        if role == "display":
            family, weight = (semibold, "normal") if semibold else (body, "bold")
        elif role == "mono":
            family, weight = mono, "normal"
        else:
            family, weight = body, "normal"
        try:
            fonts[name] = tkfont.Font(root, name=name, family=family, size=size, weight=weight)
        except tk.TclError:  # already created for this interpreter
            fonts[name] = tkfont.Font(root, name=name, exists=True)
            fonts[name].configure(family=family, size=size, weight=weight)
    # Classic Tk widgets (menus, message boxes on Linux, Text) use the body font too.
    for named in ("TkDefaultFont", "TkTextFont", "TkMenuFont"):
        try:
            tkfont.nametofont(named, root=root).configure(family=body, size=10)
        except tk.TclError:
            pass
    return fonts


# --- ttk styles -------------------------------------------------------------------------------
def apply_theme(root: tk.Tk, mode: str = "light") -> Palette:
    """Activate a palette, create the named fonts and (re)configure every ttk style."""
    global SCALE
    C.palette = PALETTES.get(mode, LIGHT)
    p = C.palette
    SCALE = max(1.0, root.winfo_fpixels("1i") / 96.0)
    if not hasattr(root, "_app_fonts"):
        # Keep references: a tkinter Font object deletes its named font when garbage collected.
        root._app_fonts = _create_fonts(root)  # type: ignore[attr-defined]
    body = root._app_fonts[FONT_BODY]  # type: ignore[attr-defined]
    row_height = body.metrics("linespace") + px(14)
    charts.set_palette(charts.ChartPalette(
        series_1=p.series_1, series_2=p.series_2, surface=p.chart_surface, grid=p.chart_grid,
        baseline=p.chart_baseline, text_primary=p.chart_text, text_secondary=p.chart_text_muted,
        tooltip_bg=p.surface, tooltip_border=p.border_strong,
    ))

    root.configure(background=p.app_bg)
    root.option_add("*tearOff", False)
    root.option_add("*Menu.font", FONT_BODY)
    root.option_add("*TCombobox*Listbox.font", FONT_BODY)
    root.option_add("*TCombobox*Listbox.background", p.input_bg)
    root.option_add("*TCombobox*Listbox.foreground", p.text)
    root.option_add("*TCombobox*Listbox.selectBackground", p.accent_soft)
    root.option_add("*TCombobox*Listbox.selectForeground", p.text)

    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(
        ".", background=p.app_bg, foreground=p.text, font=FONT_BODY, bordercolor=p.border, lightcolor=p.surface,
        darkcolor=p.border, troughcolor=p.trough, focuscolor=p.focus, selectbackground=p.accent_soft,
        selectforeground=p.text, insertcolor=p.text, fieldbackground=p.input_bg,
    )
    style.map(".", foreground=[("disabled", p.text_disabled)])

    # Frames and labels
    style.configure("TFrame", background=p.app_bg)
    style.configure("Card.TFrame", background=p.surface)
    style.configure("Sunken.TFrame", background=p.surface_sunken)
    style.configure("Status.TFrame", background=p.surface_sunken)
    style.configure("TLabel", background=p.app_bg, foreground=p.text)
    style.configure("Muted.TLabel", foreground=p.text_muted)
    style.configure("Display.TLabel", font=FONT_DISPLAY)
    style.configure("Purpose.TLabel", foreground=p.text_muted)
    style.configure("Card.TLabel", background=p.surface)
    style.configure("CardBold.TLabel", background=p.surface, font=FONT_BODY_BOLD)
    style.configure("CardMuted.TLabel", background=p.surface, foreground=p.text_muted, font=FONT_SMALL)
    style.configure("CardHint.TLabel", background=p.surface, foreground=p.text_muted, font=FONT_SMALL)
    style.configure("CardError.TLabel", background=p.surface, foreground=p.danger_text, font=FONT_SMALL_BOLD)
    style.configure("CardTitle.TLabel", background=p.surface, font=FONT_H2)
    style.configure("Field.TLabel", background=p.surface, foreground=p.text, font=FONT_SMALL_BOLD)
    style.configure("Section.TLabel", background=p.surface, foreground=p.text_muted, font=FONT_SMALL_BOLD)
    style.configure("Stat.TLabel", background=p.surface, font=FONT_STAT)
    style.configure("Preview.TLabel", background=p.surface, foreground=p.accent_text, font=FONT_PREVIEW)
    style.configure("Link.TLabel", background=p.surface, foreground=p.accent_text, font=FONT_BODY_BOLD)
    style.configure("Status.TLabel", background=p.surface_sunken, foreground=p.text_muted, font=FONT_SMALL)
    style.configure("StatusSuccess.TLabel", background=p.surface_sunken, foreground=p.success_text,
                    font=FONT_SMALL_BOLD)
    style.configure("StatusError.TLabel", background=p.surface_sunken, foreground=p.danger_text,
                    font=FONT_SMALL_BOLD)
    style.configure("StatusInfo.TLabel", background=p.surface_sunken, foreground=p.text, font=FONT_SMALL)

    # Buttons: secondary (default), primary, danger, ghost, plus small and icon sizes
    pad_x, pad_y = px(SPACE["lg"]), px(6)
    # clam draws the 1-pixel outline (bordercolor) only for a raised relief; light and dark colours equal the
    # background, so the button still looks flat.
    style.configure("TButton", padding=(pad_x, pad_y), font=FONT_BUTTON, background=p.surface, foreground=p.text,
                    bordercolor=p.border_strong, lightcolor=p.surface, darkcolor=p.surface, relief="raised",
                    focusthickness=1, focuscolor=p.focus)
    style.map("TButton",
              background=[("disabled", p.surface_alt), ("pressed", p.surface_sunken), ("active", p.surface_alt)],
              lightcolor=[("pressed", p.surface_sunken), ("active", p.surface_alt)],
              darkcolor=[("pressed", p.surface_sunken), ("active", p.surface_alt)],
              bordercolor=[("focus", p.focus), ("active", p.text_muted)],
              foreground=[("disabled", p.text_disabled)])
    style.configure("Secondary.TButton")
    base, hover, pressed, disabled = p.primary, p.primary_hover, p.primary_pressed, p.primary_disabled
    style.configure("Primary.TButton", background=base, foreground=p.text_on_primary, bordercolor=base,
                    lightcolor=base, darkcolor=base)
    style.map("Primary.TButton",
              background=[("disabled", disabled), ("pressed", pressed), ("active", hover)],
              lightcolor=[("disabled", disabled), ("pressed", pressed), ("active", hover)],
              darkcolor=[("disabled", disabled), ("pressed", pressed), ("active", hover)],
              bordercolor=[("disabled", disabled), ("focus", p.text), ("pressed", pressed), ("active", hover)],
              foreground=[("disabled", p.text_on_primary)])
    # Danger: red text and outline on the card colour, filling with a red tint on hover and press. Deleting is
    # always confirmed, so the button itself does not need to shout.
    style.configure("Danger.TButton", background=p.surface, foreground=p.danger_text, bordercolor=p.danger_text,
                    lightcolor=p.surface, darkcolor=p.surface)
    style.map("Danger.TButton",
              background=[("disabled", p.surface_alt), ("pressed", p.danger_soft), ("active", p.danger_soft)],
              lightcolor=[("pressed", p.danger_soft), ("active", p.danger_soft)],
              darkcolor=[("pressed", p.danger_soft), ("active", p.danger_soft)],
              bordercolor=[("disabled", p.border), ("focus", p.danger_text), ("pressed", p.danger_pressed),
                           ("active", p.danger_hover)],
              foreground=[("disabled", p.text_disabled)])
    style.configure("Ghost.TButton", background=p.surface, foreground=p.accent_text, bordercolor=p.surface,
                    lightcolor=p.surface, darkcolor=p.surface, padding=(px(SPACE["sm"]), px(4)))
    style.map("Ghost.TButton", background=[("pressed", p.accent_soft), ("active", p.accent_soft)],
              lightcolor=[("pressed", p.accent_soft), ("active", p.accent_soft)],
              darkcolor=[("pressed", p.accent_soft), ("active", p.accent_soft)],
              bordercolor=[("focus", p.focus), ("active", p.accent_soft)],
              foreground=[("disabled", p.text_disabled)])
    style.configure("GhostPage.TButton", background=p.app_bg, foreground=p.accent_text, bordercolor=p.app_bg,
                    lightcolor=p.app_bg, darkcolor=p.app_bg, padding=(px(SPACE["sm"]), px(4)))
    style.map("GhostPage.TButton", background=[("pressed", p.accent_soft), ("active", p.accent_soft)],
              bordercolor=[("focus", p.focus), ("active", p.accent_soft)])
    small = (px(SPACE["md"]), px(3))
    style.configure("Small.TButton", padding=small, font=FONT_SMALL_BOLD)
    style.configure("SmallPrimary.TButton", padding=small, font=FONT_SMALL_BOLD)
    style.configure("SmallDanger.TButton", padding=small, font=FONT_SMALL_BOLD)
    for name, parent in (("SmallPrimary", "Primary"), ("SmallDanger", "Danger")):
        for option in ("background", "foreground", "bordercolor", "lightcolor", "darkcolor"):
            style.configure(f"{name}.TButton", **{option: style.lookup(f"{parent}.TButton", option)})
        style.map(f"{name}.TButton", **{k: style.map(f"{parent}.TButton", k)
                                        for k in ("background", "lightcolor", "darkcolor", "bordercolor",
                                                  "foreground")})
    style.configure("Icon.TButton", padding=(px(6), px(3)), font=FONT_BODY)

    # Inputs: a strong border that turns blue on focus and red when invalid
    field_pad = (px(SPACE["sm"]), px(5))
    for widget in ("TEntry", "TCombobox", "TSpinbox"):
        style.configure(widget, fieldbackground=p.input_bg, foreground=p.text, bordercolor=p.border_strong,
                        lightcolor=p.input_bg, darkcolor=p.input_bg, padding=field_pad, insertcolor=p.text,
                        arrowcolor=p.text_muted, background=p.surface)
        style.map(widget, fieldbackground=[("disabled", p.input_disabled), ("readonly", p.input_bg)],
                  bordercolor=[("focus", p.focus), ("hover", p.text_muted)],
                  lightcolor=[("focus", p.focus)], foreground=[("disabled", p.text_disabled)],
                  arrowcolor=[("disabled", p.text_disabled)])
        style.configure(f"Invalid.{widget}", fieldbackground=p.invalid_bg, bordercolor=p.danger_text,
                        lightcolor=p.invalid_bg)
        style.map(f"Invalid.{widget}", bordercolor=[("focus", p.danger_text)], lightcolor=[("focus", p.danger_text)])
    style.map("TCombobox", selectbackground=[("readonly", p.input_bg)], selectforeground=[("readonly", p.text)])
    style.configure("TCombobox", arrowsize=px(13))
    style.configure("TSpinbox", arrowsize=px(12))
    for widget in ("TRadiobutton", "TCheckbutton"):
        style.configure(widget, background=p.app_bg, foreground=p.text, indicatorbackground=p.input_bg,
                        indicatorforeground=p.text_on_primary, upperbordercolor=p.border_strong,
                        lowerbordercolor=p.border_strong, focuscolor=p.focus, indicatorsize=px(14),
                        indicatormargin=(0, px(1), px(6), px(1)))
        style.map(widget, background=[("active", p.app_bg)],
                  indicatorbackground=[("selected", p.primary), ("pressed", p.accent_soft)])
        style.configure(f"Card.{widget}", background=p.surface)
        style.map(f"Card.{widget}", background=[("active", p.surface)])

    # Tables: taller rows, zebra stripes (set per row), a quiet header and a soft selection
    style.configure("Treeview", background=p.surface, fieldbackground=p.surface, foreground=p.text,
                    rowheight=row_height, bordercolor=p.border, borderwidth=0, lightcolor=p.surface,
                    darkcolor=p.surface)
    style.map("Treeview", background=[("selected", p.accent_soft)], foreground=[("selected", p.text)])
    style.configure("Treeview.Heading", background=p.surface_sunken, foreground=p.text_muted, font=FONT_SMALL_BOLD,
                    padding=(px(SPACE["sm"]), px(7)), relief="flat", bordercolor=p.border,
                    lightcolor=p.surface_sunken, darkcolor=p.border)
    style.map("Treeview.Heading", background=[("active", p.border)], foreground=[("active", p.text)])

    # Tabs (Help window)
    style.configure("TNotebook", background=p.surface, bordercolor=p.border, tabmargins=(0, 0, 0, 0))
    style.configure("TNotebook.Tab", background=p.surface_sunken, foreground=p.text_muted, font=FONT_BODY_BOLD,
                    padding=(px(SPACE["lg"]), px(SPACE["sm"])), bordercolor=p.border, lightcolor=p.surface_sunken)
    # clam gives the selected tab smaller padding by default; keep every tab the same size.
    tab_pad = (px(SPACE["lg"]), px(SPACE["sm"]))
    style.map("TNotebook.Tab", background=[("selected", p.surface), ("active", p.surface_alt)],
              foreground=[("selected", p.accent_text), ("active", p.text)],
              lightcolor=[("selected", p.surface)], padding=[("selected", tab_pad)],
              expand=[("selected", (0, 0, 0, 0))])

    # Progress bars: one style per goal status
    thickness = px(SIZE["progress_thickness"])
    for name, colour in (("Good", p.success), ("Track", p.primary), ("Warn", p.warning), ("Muted", p.muted_bar),
                         ("Danger", p.danger)):
        style.configure(f"{name}.Horizontal.TProgressbar", background=colour, troughcolor=p.trough,
                        bordercolor=p.trough, lightcolor=colour, darkcolor=colour, thickness=thickness)

    # Thin, flat scrollbars
    for orient in ("Vertical", "Horizontal"):
        style.configure(f"{orient}.TScrollbar", background=p.border_strong, troughcolor=p.surface_alt,
                        bordercolor=p.surface_alt, arrowcolor=p.text_muted, lightcolor=p.border_strong,
                        darkcolor=p.border_strong, gripcount=0, arrowsize=px(11))
        style.map(f"{orient}.TScrollbar", background=[("active", p.text_disabled), ("pressed", p.text_muted)])
    style.configure("TSeparator", background=p.border)
    style.configure("TPanedwindow", background=p.app_bg)
    return p


# --- Status badges ------------------------------------------------------------------------------
STATUS_ICONS = {GoalStatus.ACHIEVED: "✓", GoalStatus.ON_TRACK: "●", GoalStatus.BEHIND: "▲", GoalStatus.NO_DATA: "○"}

STATUS_BAR_STYLES: dict[GoalStatus, str] = {
    GoalStatus.ACHIEVED: "Good.Horizontal.TProgressbar",
    GoalStatus.ON_TRACK: "Track.Horizontal.TProgressbar",
    GoalStatus.BEHIND: "Warn.Horizontal.TProgressbar",
    GoalStatus.NO_DATA: "Muted.Horizontal.TProgressbar",
}


def badge_colours(status: GoalStatus) -> tuple[str, str, str]:
    """(icon, background, foreground) for a goal status badge: icon + text, never colour alone."""
    p = C.palette
    background, foreground = {
        GoalStatus.ACHIEVED: (p.success_soft, p.success_text),
        GoalStatus.ON_TRACK: (p.accent_soft, p.accent_soft_text),
        GoalStatus.BEHIND: (p.warning_soft, p.warning_text),
        GoalStatus.NO_DATA: (p.neutral_soft, p.neutral_text),
    }[status]
    return STATUS_ICONS[status], background, foreground


def palette_fields() -> list[str]:
    """Names of every colour token (used by tests)."""
    return [f.name for f in fields(Palette) if f.name != "name"]
