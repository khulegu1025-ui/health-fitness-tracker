"""Line icons drawn on a ``tk.Canvas``.

Every icon is designed on a 24 x 24 grid with round line ends and the same
stroke width, so the set looks consistent at any size and in both themes. No
image files or icon fonts are needed, which keeps the app identical on Windows,
macOS and Linux.
"""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from . import theme

Drawer = Callable[["_Pen"], None]


class _Pen:
    """Draws in 24-unit icon coordinates, scaled and offset onto a canvas."""

    def __init__(self, canvas: tk.Canvas, x: float, y: float, size: float, colour: str, tag: str) -> None:
        self.canvas = canvas
        self.x, self.y = x, y
        self.k = size / 24.0
        self.colour = colour
        self.width = max(1.4, 1.8 * self.k)
        self.tag = tag

    def _p(self, *points: float) -> list[float]:
        out = []
        for index, value in enumerate(points):
            out.append((self.x if index % 2 == 0 else self.y) + value * self.k)
        return out

    def line(self, *points: float) -> None:
        self.canvas.create_line(*self._p(*points), fill=self.colour, width=self.width, capstyle="round",
                                joinstyle="round", tags=self.tag)

    def rect(self, x0: float, y0: float, x1: float, y1: float, fill: str = "") -> None:
        self.canvas.create_rectangle(*self._p(x0, y0, x1, y1), outline=self.colour, width=self.width,
                                     fill=fill, tags=self.tag)

    def oval(self, x0: float, y0: float, x1: float, y1: float, fill: str = "") -> None:
        self.canvas.create_oval(*self._p(x0, y0, x1, y1), outline=self.colour, width=self.width, fill=fill,
                                tags=self.tag)

    def dot(self, cx: float, cy: float, r: float = 1.3) -> None:
        self.canvas.create_oval(*self._p(cx - r, cy - r, cx + r, cy + r), outline="", fill=self.colour,
                                tags=self.tag)

    def arc(self, x0: float, y0: float, x1: float, y1: float, start: float, extent: float) -> None:
        self.canvas.create_arc(*self._p(x0, y0, x1, y1), start=start, extent=extent, style="arc",
                               outline=self.colour, width=self.width, tags=self.tag)

    def text(self, cx: float, cy: float, value: str) -> None:
        self.canvas.create_text(*self._p(cx, cy), text=value, fill=self.colour, font=theme.FONT_SMALL_BOLD,
                                tags=self.tag)


def _dashboard(p: _Pen) -> None:
    p.rect(3.5, 3.5, 10.5, 10.5)
    p.rect(13.5, 3.5, 20.5, 10.5)
    p.rect(3.5, 13.5, 10.5, 20.5)
    p.rect(13.5, 13.5, 20.5, 20.5)


def _calendar(p: _Pen) -> None:
    p.rect(3.5, 5.5, 20.5, 20.5)
    p.line(3.5, 10, 20.5, 10)
    p.line(8, 3, 8, 7.5)
    p.line(16, 3, 16, 7.5)
    for cx in (8, 12, 16):
        p.dot(cx, 14)
    p.dot(8, 17.5)
    p.dot(12, 17.5)


def _log(p: _Pen) -> None:
    p.oval(3, 3, 21, 21)
    p.line(12, 7.5, 12, 16.5)
    p.line(7.5, 12, 16.5, 12)


def _exercises(p: _Pen) -> None:   # dumbbell
    p.line(7, 12, 17, 12)
    p.rect(4, 7.5, 7, 16.5)
    p.rect(17, 7.5, 20, 16.5)
    p.line(2, 10, 2, 14)
    p.line(22, 10, 22, 14)


def _meals(p: _Pen) -> None:       # bowl with steam
    p.arc(3, 3, 21, 21, 180, 180)
    p.line(3, 12, 21, 12)
    p.line(9, 20.6, 15, 20.6)
    p.line(9, 8.5, 9.8, 6.8, 9, 5, 9.8, 3.3)
    p.line(14.2, 8.5, 15, 6.8, 14.2, 5, 15, 3.3)


def _search(p: _Pen) -> None:
    p.oval(3.5, 3.5, 16, 16)
    p.line(14.5, 14.5, 20.5, 20.5)


def _goals(p: _Pen) -> None:       # target
    p.oval(3, 3, 21, 21)
    p.oval(7.5, 7.5, 16.5, 16.5)
    p.dot(12, 12, 1.8)


def _charts(p: _Pen) -> None:      # bar chart
    p.line(3.5, 20.5, 20.5, 20.5)
    p.line(6.5, 20.5, 6.5, 13)
    p.line(11.5, 20.5, 11.5, 6)
    p.line(16.5, 20.5, 16.5, 10)


def _reports(p: _Pen) -> None:     # document with lines
    p.line(5, 3, 15, 3, 19, 7, 19, 21, 5, 21, 5, 3)
    p.line(15, 3, 15, 7, 19, 7)
    p.line(8.5, 11.5, 15.5, 11.5)
    p.line(8.5, 15, 15.5, 15)
    p.line(8.5, 18, 12.5, 18)


def _settings(p: _Pen) -> None:    # sliders
    p.line(4, 7, 20, 7)
    p.line(4, 12, 20, 12)
    p.line(4, 17, 20, 17)
    for cx, cy in ((9, 7), (15.5, 12), (7.5, 17)):
        p.oval(cx - 2.2, cy - 2.2, cx + 2.2, cy + 2.2, fill=p.canvas.cget("bg"))


def _help(p: _Pen) -> None:
    p.oval(3, 3, 21, 21)
    p.arc(8.6, 6.8, 15.4, 13.6, 160, -250)
    p.line(12, 13.6, 12, 14.6)
    p.dot(12, 17.6)


def _info(p: _Pen) -> None:
    p.oval(3, 3, 21, 21)
    p.line(12, 11, 12, 17)
    p.dot(12, 7.6)


def _check(p: _Pen) -> None:
    p.oval(3, 3, 21, 21)
    p.line(7.8, 12.3, 10.8, 15.3, 16.5, 9)


def _error(p: _Pen) -> None:
    p.oval(3, 3, 21, 21)
    p.line(9, 9, 15, 15)
    p.line(15, 9, 9, 15)


def _pulse(p: _Pen) -> None:       # brand mark: heart-rate line
    p.line(2, 13, 7, 13, 9.5, 6, 13.5, 19, 16, 11, 17.5, 13, 22, 13)


def _plus(p: _Pen) -> None:
    p.line(12, 5, 12, 19)
    p.line(5, 12, 19, 12)


def _clock(p: _Pen) -> None:
    p.oval(3, 3, 21, 21)
    p.line(12, 7, 12, 12, 15.5, 14)


def _flame(p: _Pen) -> None:
    p.line(12, 21, 8, 19.5, 6.5, 15.5, 8, 11, 10.5, 8.5, 11.5, 3.5, 14.5, 7.5, 17, 11.5, 17.5, 15.5,
           16, 19.5, 12, 21)


ICONS: dict[str, Drawer] = {
    "dashboard": _dashboard, "calendar": _calendar, "log": _log, "exercises": _exercises, "meals": _meals,
    "search": _search, "goals": _goals, "charts": _charts, "reports": _reports, "settings": _settings,
    "help": _help, "info": _info, "check": _check, "error": _error, "pulse": _pulse, "plus": _plus,
    "clock": _clock, "flame": _flame,
}


def draw_icon(canvas: tk.Canvas, name: str, x: float, y: float, size: float, colour: str,
              tag: str = "icon") -> None:
    """Draw icon *name* with its top-left corner at (x, y)."""
    ICONS[name](_Pen(canvas, x, y, size, colour, tag))


class Icon(tk.Canvas):
    """A single icon as a widget. ``set_colours`` repaints it (hover, active, theme change)."""

    def __init__(self, parent: tk.Misc, name: str, *, size: int = 18, colour: str | None = None,
                 background: str | None = None, padding: int = 0) -> None:
        pixels = theme.px(size)
        pad = theme.px(padding)
        super().__init__(parent, width=pixels + 2 * pad, height=pixels + 2 * pad, highlightthickness=0, bd=0,
                         bg=background or theme.C.surface)
        self.name = name
        self._size = pixels
        self._pad = pad
        self._colour = colour or theme.C.text_muted
        self.redraw()

    def redraw(self) -> None:
        self.delete("all")
        draw_icon(self, self.name, self._pad, self._pad, self._size, self._colour)

    def set_colours(self, colour: str, background: str | None = None) -> None:
        self._colour = colour
        if background is not None:
            self.configure(bg=background)
        self.redraw()


class IconTile(tk.Canvas):
    """An icon centred in a soft rounded square (page headers, welcome steps, empty states)."""

    def __init__(self, parent: tk.Misc, name: str, *, size: int = 24, tile: int = 44, colour: str | None = None,
                 tint: str | None = None, background: str | None = None, round_tile: bool = False) -> None:
        tile_px = theme.px(tile)
        super().__init__(parent, width=tile_px, height=tile_px, highlightthickness=0, bd=0,
                         bg=background or theme.C.app_bg)
        tint = tint or theme.C.accent_soft
        if round_tile:
            self.create_oval(0, 0, tile_px - 1, tile_px - 1, fill=tint, outline="")
        else:
            _rounded_rect(self, 0, 0, tile_px - 1, tile_px - 1, theme.px(theme.RADIUS["md"]), tint)
        icon_px = theme.px(size)
        offset = (tile_px - icon_px) / 2
        draw_icon(self, name, offset, offset, icon_px, colour or theme.C.accent_text)


def _rounded_rect(canvas: tk.Canvas, x0: float, y0: float, x1: float, y1: float, r: float, fill: str) -> None:
    """A filled rounded rectangle made of a smoothed polygon."""
    r = min(r, (x1 - x0) / 2, (y1 - y0) / 2)
    points = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1, x0, y1,
              x0, y1 - r, x0, y0 + r, x0, y0]
    canvas.create_polygon(points, smooth=True, fill=fill, outline="")


rounded_rect = _rounded_rect
