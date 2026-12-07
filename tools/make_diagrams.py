"""Render the report's diagrams (architecture, ER, wireframe, three flowcharts) as PNG files.

Usage: python tools/make_diagrams.py docs/diagrams
Every figure is drawn in inches at print size (6.5 in wide), so the fonts stay readable in Word.
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Circle, Ellipse, FancyArrowPatch, FancyBboxPatch, Polygon, Rectangle  # noqa: E402

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
plt.rcParams["font.family"] = ["Segoe UI", "DejaVu Sans"]
plt.rcParams["font.size"] = 8.5

TEXT = "#1f2933"
MUTED = "#5b6b7f"
LINE = "#5f6e80"
BORDER = "#9aa7b6"
ACCENT = "#257de0"
ACCENT_LIGHT = "#e8f1fc"
NAVY = "#17202c"
ORANGE = "#f47230"
ORANGE_LIGHT = "#fdeee6"
PANEL = "#f3f5f8"
DB_FILL = "#eef1f6"
WHITE = "#ffffff"
DPI = 220


def canvas(width: float, height: float):
    fig = plt.figure(figsize=(width, height), dpi=DPI)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, width)
    ax.set_ylim(0, height)
    ax.set_aspect("equal")
    ax.axis("off")
    return fig, ax


def save(fig, name: str) -> None:
    """Save, then crop the white margin so every figure is exactly as big as its content."""
    from PIL import Image, ImageChops

    path = OUT / f"{name}.png"
    fig.savefig(path, dpi=DPI, facecolor=WHITE)
    plt.close(fig)
    image = Image.open(path).convert("RGB")
    box = ImageChops.difference(image, Image.new("RGB", image.size, WHITE)).getbbox()
    if box:
        pad = 24
        box = (max(box[0] - pad, 0), max(box[1] - pad, 0), min(box[2] + pad, image.width),
               min(box[3] + pad, image.height))
        image.crop(box).save(path, dpi=(DPI, DPI))
    print("wrote", path, Image.open(path).size)


class Node:
    """A flowchart shape. (x, y) is the centre; ports return edge midpoints."""

    STYLES = {
        "process": (WHITE, BORDER, TEXT),
        "terminal": (NAVY, NAVY, WHITE),
        "decision": (ACCENT_LIGHT, ACCENT, TEXT),
        "error": (ORANGE_LIGHT, ORANGE, TEXT),
        "db": (DB_FILL, LINE, TEXT),
        "dialog": (WHITE, ACCENT, TEXT),
    }

    def __init__(self, ax, x, y, w, h, text, kind="process", size=8.5, bold=False):
        self.x, self.y, self.w, self.h = x, y, w, h
        fill, edge, ink = self.STYLES[kind]
        if kind == "decision":
            patch = Polygon([(x, y + h / 2), (x + w / 2, y), (x, y - h / 2), (x - w / 2, y)],
                            closed=True, fc=fill, ec=edge, lw=1.1, joinstyle="round")
        else:
            radius = h / 2 if kind == "terminal" else 0.06
            patch = FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle=f"round,pad=0,rounding_size={radius}",
                                   fc=fill, ec=edge, lw=1.6 if kind == "dialog" else 1.0)
        ax.add_patch(patch)
        ax.text(x, y, text, ha="center", va="center", fontsize=size, color=ink, linespacing=1.3,
                fontweight="bold" if bold or kind == "terminal" else "normal", zorder=5)

    def top(self, dx=0.0):
        return (self.x + dx, self.y + self.h / 2)

    def bottom(self, dx=0.0):
        return (self.x + dx, self.y - self.h / 2)

    def left(self, dy=0.0):
        return (self.x - self.w / 2, self.y + dy)

    def right(self, dy=0.0):
        return (self.x + self.w / 2, self.y + dy)


def route(ax, *points, head=True, color=LINE):
    """Draw an orthogonal connector through the points, with an arrowhead on the last segment."""
    pts = list(points)
    last = len(pts) - 2 if head else len(pts) - 1
    for a, b in zip(pts[:last], pts[1:last + 1]):
        ax.add_line(Line2D([a[0], b[0]], [a[1], b[1]], color=color, lw=1.1, solid_capstyle="round", zorder=2))
    if head:
        ax.add_patch(FancyArrowPatch(pts[-2], pts[-1], arrowstyle="-|>", mutation_scale=9, color=color, lw=1.1,
                                     shrinkA=0, shrinkB=0, zorder=3))


def label(ax, x, y, text, ha="left", size=7.5, color=MUTED, bold=False):
    ax.text(x, y, text, ha=ha, va="center", fontsize=size, color=color, zorder=6,
            fontweight="bold" if bold else "normal",
            bbox=dict(boxstyle="round,pad=0.12", fc=WHITE, ec="none"))


class Stack:
    """Places nodes top to bottom in one column with a fixed gap."""

    def __init__(self, top, gap=0.24):
        self.cursor = top
        self.gap = gap

    def next(self, h):
        y = self.cursor - h / 2
        self.cursor -= h + self.gap
        return y


# --------------------------------------------------------------------------- architecture
def architecture() -> None:
    fig, ax = canvas(6.5, 5.45)

    def panel(y0, y1, title, subtitle):
        ax.add_patch(FancyBboxPatch((0.08, y0), 6.34, y1 - y0, boxstyle="round,pad=0,rounding_size=0.1",
                                    fc=PANEL, ec="#dfe3e8", lw=1.0))
        ax.text(0.22, y1 - 0.17, title, fontsize=9, fontweight="bold", color=TEXT, va="center")
        ax.text(0.22 + len(title) * 0.067 + 0.12, y1 - 0.17, subtitle, fontsize=7.5, color=MUTED, va="center")

    panel(3.55, 5.37, "Presentation layer", "fitness_tracker/ui")
    panel(1.86, 3.40, "Business layer", "rules and formulas")
    panel(0.08, 1.71, "Data layer", "SQL and storage")

    width, gap = 1.4, 0.12
    xs = [0.3 + width / 2 + k * (width + gap) for k in range(4)]
    y_ui = 4.4
    app = Node(ax, xs[0], y_ui, width, 0.98, "App (app.py)\nicon sidebar\nshortcuts · toasts\nwelcome · tour · help",
               size=7.5)
    views = Node(ax, xs[1], y_ui, width, 0.98, "10 sections\n(views/*.py)\nall built on\nBaseView", size=7.5)
    parts = Node(ax, xs[2], y_ui, width, 0.98, "Components\ncomponents.py\nwidgets · forms\ndialogs", size=7.5)
    design = Node(ax, xs[3], y_ui, width, 0.98, "Design system\ntheme.py: tokens,\nttk styles, palettes\nicons.py",
                  kind="dialog", size=7.5)
    route(ax, app.right(), views.left())
    route(ax, views.right(), parts.left())
    route(ax, parts.right(), design.left())
    label(ax, xs[2] - 0.66, y_ui - 0.66, "light and dark palettes · 8 px spacing grid · Segoe UI type scale",
          size=6.5)

    service = Node(ax, 2.2, 2.5, 2.6, 0.86, "TrackerService\n(services.py)\nvalidation · calculations\npreferences",
                   kind="dialog", size=8)
    pure = Node(ax, 5.0, 2.5, 2.4, 0.78, "Pure modules\ncalculations · analytics · validation\ncharts · reports",
                size=8)
    route(ax, views.bottom(), (xs[1], service.y + service.h / 2))
    route(ax, service.right(), pure.left())

    repos = Node(ax, 2.2, 0.78, 2.4, 0.78, "Repositories\n(repositories.py)\nparameterised SQL only", size=8)
    database = Node(ax, 4.35, 0.78, 1.45, 0.78, "Database\n(db.py)\ntransactions", size=8)
    route(ax, service.bottom(), repos.top())
    route(ax, repos.right(), database.left())

    # SQLite file as a cylinder
    cx, cy, cw, ch, e = 5.78, 0.78, 0.92, 0.86, 0.2
    ax.add_patch(Ellipse((cx, cy - ch / 2 + e / 2), cw, e, fc=DB_FILL, ec=LINE, lw=1.0))
    ax.add_patch(Rectangle((cx - cw / 2, cy - ch / 2 + e / 2), cw, ch - e, fc=DB_FILL, ec="none"))
    ax.add_line(Line2D([cx - cw / 2] * 2, [cy - ch / 2 + e / 2, cy + ch / 2 - e / 2], color=LINE, lw=1.0))
    ax.add_line(Line2D([cx + cw / 2] * 2, [cy - ch / 2 + e / 2, cy + ch / 2 - e / 2], color=LINE, lw=1.0))
    ax.add_patch(Ellipse((cx, cy + ch / 2 - e / 2), cw, e, fc=DB_FILL, ec=LINE, lw=1.0))
    ax.text(cx, cy - 0.08, "SQLite file\ndata/*.db", ha="center", va="center", fontsize=7.5, color=TEXT,
            linespacing=1.25)
    route(ax, database.right(), (cx - cw / 2, cy))

    label(ax, xs[1] + 0.07, 3.48, "calls", size=7)
    label(ax, 2.27, 1.79, "calls", size=7)
    save(fig, "architecture")


# --------------------------------------------------------------------------- ER diagram
ROW = 0.19
HEADER = 0.27


def entity(ax, x, top, w, name, fields):
    """Draw a table box. fields = [(key, name, type)]. Returns the box bounds."""
    height = HEADER + ROW * len(fields) + 0.06
    ax.add_patch(FancyBboxPatch((x, top - height), w, height, boxstyle="round,pad=0,rounding_size=0.05",
                                fc=WHITE, ec=BORDER, lw=1.0, zorder=2))
    ax.add_patch(FancyBboxPatch((x, top - HEADER), w, HEADER, boxstyle="round,pad=0,rounding_size=0.05",
                                fc=NAVY, ec=NAVY, lw=1.0, zorder=3))
    ax.text(x + 0.09, top - HEADER / 2, name, color=WHITE, fontsize=8.5, fontweight="bold", va="center", zorder=4)
    for i, (key, field, kind) in enumerate(fields):
        y = top - HEADER - ROW * (i + 0.5) - 0.03
        if i % 2:
            ax.add_patch(Rectangle((x + 0.01, y - ROW / 2), w - 0.02, ROW, fc="#f6f8fa", ec="none", zorder=2))
        if key:
            ax.text(x + 0.08, y, key, fontsize=6.5, fontweight="bold",
                    color=ORANGE if key == "FK" else ACCENT, va="center", zorder=4)
        ax.text(x + 0.33, y, field, fontsize=7.5, color=TEXT, va="center", zorder=4)
        ax.text(x + w - 0.08, y, kind, fontsize=6.5, color=MUTED, va="center", ha="right", zorder=4)
    return {"x0": x, "x1": x + w, "top": top, "bottom": top - height}


def row_y(box, index):
    return box["top"] - HEADER - ROW * (index + 0.5) - 0.03


def crow_foot(ax, end, direction, color=LINE):
    """'Many' end: three toes touching the entity at *end*; direction points into the entity."""
    dx, dy = direction
    px, py = -dy, dx
    apex = (end[0] - dx * 0.16, end[1] - dy * 0.16)
    for k in (-1, 0, 1):
        toe = (end[0] + px * 0.07 * k, end[1] + py * 0.07 * k)
        ax.add_line(Line2D([apex[0], toe[0]], [apex[1], toe[1]], color=color, lw=1.1, zorder=3))


def one_bar(ax, end, direction, color=LINE):
    dx, dy = direction
    px, py = -dy, dx
    for offset in (0.07, 0.12):
        c = (end[0] - dx * offset, end[1] - dy * offset)
        ax.add_line(Line2D([c[0] - px * 0.07, c[0] + px * 0.07], [c[1] - py * 0.07, c[1] + py * 0.07],
                           color=color, lw=1.1, zorder=3))


def er_diagram() -> None:
    fig, ax = canvas(6.5, 5.9)
    w, gap = 1.84, 0.39
    xs = (0.1, 0.1 + w + gap, 0.1 + 2 * (w + gap))
    exercises = entity(ax, xs[0], 5.45, w, "exercises", [
        ("PK", "id", "INTEGER"), ("UK", "name", "TEXT"), ("", "tracking_type", "TEXT"),
        ("", "calorie_basis", "TEXT"), ("", "met_value", "REAL"), ("", "calories_per_unit", "REAL"),
        ("", "seconds_per_rep", "REAL"), ("", "minutes_per_km", "REAL"), ("", "description", "TEXT"),
    ])
    entries = entity(ax, xs[1], 5.45, w, "exercise_entries", [
        ("PK", "id", "INTEGER"), ("FK", "daily_log_id", "INTEGER"), ("FK", "exercise_id", "INTEGER"),
        ("", "sets", "INTEGER"), ("", "reps", "INTEGER"), ("", "distance_km", "REAL"),
        ("", "duration_min", "REAL"), ("", "duration_estimated", "INTEGER"), ("", "calories_burned", "REAL"),
        ("", "weight_kg_used", "REAL"), ("", "notes", "TEXT"),
    ])
    days = entity(ax, xs[2], 5.45, w, "daily_logs", [
        ("PK", "id", "INTEGER"), ("UK", "log_date", "TEXT"), ("", "weight_kg", "REAL"), ("", "notes", "TEXT"),
    ])
    meals = entity(ax, xs[2], 3.85, w, "meal_entries", [
        ("PK", "id", "INTEGER"), ("FK", "daily_log_id", "INTEGER"), ("", "name", "TEXT"),
        ("", "meal_type", "TEXT"), ("", "calories", "REAL"), ("", "protein_g", "REAL"),
        ("", "carbs_g", "REAL"), ("", "fat_g", "REAL"), ("", "notes", "TEXT"),
    ])
    goals = entity(ax, xs[0], 2.85, w, "goals", [
        ("PK", "id", "INTEGER"), ("", "goal_type", "TEXT"), ("", "target_value", "REAL"),
        ("", "baseline_value", "REAL"), ("", "start_date", "TEXT"), ("", "end_date", "TEXT"),
        ("", "is_active", "INTEGER"), ("", "notes", "TEXT"),
    ])
    settings = entity(ax, xs[1], 2.6, w, "app_settings", [("PK", "key", "TEXT"), ("", "value", "TEXT")])

    # exercises.id 1 --< exercise_entries.exercise_id (RESTRICT)
    y1, y2 = row_y(exercises, 0), row_y(entries, 2)
    xm = (exercises["x1"] + entries["x0"]) / 2
    route(ax, (exercises["x1"], y1), (xm, y1), (xm, y2), (entries["x0"], y2), head=False, color=ORANGE)
    one_bar(ax, (exercises["x1"], y1), (-1, 0), ORANGE)
    crow_foot(ax, (entries["x0"], y2), (1, 0), ORANGE)
    ax.text(xm, 5.62, "RESTRICT", fontsize=6.5, color=ORANGE, ha="center", va="center", fontweight="bold")

    # daily_logs.id 1 --< exercise_entries.daily_log_id (CASCADE)
    y1, y2 = row_y(days, 0), row_y(entries, 1)
    xm = (entries["x1"] + days["x0"]) / 2
    route(ax, (days["x0"], y1), (xm, y1), (xm, y2), (entries["x1"], y2), head=False, color=ACCENT)
    one_bar(ax, (days["x0"], y1), (1, 0), ACCENT)
    crow_foot(ax, (entries["x1"], y2), (-1, 0), ACCENT)
    ax.text(xm, 5.62, "CASCADE", fontsize=6.5, color=ACCENT, ha="center", va="center", fontweight="bold")

    # daily_logs 1 --< meal_entries (CASCADE)
    xm = days["x0"] + w / 2
    route(ax, (xm, days["bottom"]), (xm, meals["top"]), head=False, color=ACCENT)
    one_bar(ax, (xm, days["bottom"]), (0, 1), ACCENT)
    crow_foot(ax, (xm, meals["top"]), (0, -1), ACCENT)
    ax.text(xm + 0.1, (days["bottom"] + meals["top"]) / 2, "CASCADE", fontsize=6.5, color=ACCENT,
            va="center", fontweight="bold")

    ax.text(0.1, goals["bottom"] - 0.15, "One active goal per goal_type\n(partial unique index)", fontsize=7,
            color=MUTED, va="top", linespacing=1.3)
    ax.text(xs[1], settings["bottom"] - 0.15, "Key/value profile settings,\ne.g. the default body weight", fontsize=7,
            color=MUTED, va="top", linespacing=1.3)

    # legend
    lx, ly = xs[1], 1.25
    ax.text(lx, ly, "Legend", fontsize=7.5, fontweight="bold", color=TEXT, va="center")
    ax.text(lx, ly - 0.22, "PK", fontsize=6.5, fontweight="bold", color=ACCENT, va="center")
    ax.text(lx + 0.22, ly - 0.22, "primary key", fontsize=7, color=MUTED, va="center")
    ax.text(lx + 0.95, ly - 0.22, "UK", fontsize=6.5, fontweight="bold", color=ACCENT, va="center")
    ax.text(lx + 1.17, ly - 0.22, "unique", fontsize=7, color=MUTED, va="center")
    ax.text(lx + 1.65, ly - 0.22, "FK", fontsize=6.5, fontweight="bold", color=ORANGE, va="center")
    ax.text(lx + 1.87, ly - 0.22, "foreign key", fontsize=7, color=MUTED, va="center")
    route(ax, (lx, ly - 0.47), (lx + 0.5, ly - 0.47), head=False)
    one_bar(ax, (lx, ly - 0.47), (-1, 0))
    crow_foot(ax, (lx + 0.5, ly - 0.47), (1, 0))
    ax.text(lx + 0.62, ly - 0.47, "one day / exercise has many entries", fontsize=7, color=MUTED, va="center")
    ax.text(lx, ly - 0.72, "CASCADE: deleting a day deletes its entries.   RESTRICT: a used exercise cannot be deleted.",
            fontsize=7, color=MUTED, va="center")
    save(fig, "er_diagram")


# --------------------------------------------------------------------------- wireframe
def marker(ax, x, y, number):
    ax.add_patch(Circle((x, y), 0.11, fc=ORANGE, ec=WHITE, lw=1.2, zorder=10))
    ax.text(x, y - 0.005, str(number), ha="center", va="center", fontsize=7, color=WHITE, fontweight="bold",
            zorder=11)


def bar(ax, x, y, w, h=0.05, color="#dfe3e8"):
    ax.add_patch(FancyBboxPatch((x, y - h / 2), w, h, boxstyle="round,pad=0,rounding_size=0.02", fc=color,
                                ec="none", zorder=4))


def wireframe() -> None:
    """The layout every section shares: icon sidebar, page header with purpose and actions, cards, toast."""
    fig, ax = canvas(6.5, 4.15)
    x0, x1, y0, y1 = 0.08, 4.62, 0.08, 4.07
    ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc=PANEL, ec=BORDER, lw=1.0))
    # sidebar: icon + label + shortcut, active item with an accent strip
    sx1 = 1.22
    ax.add_patch(Rectangle((x0, y0 + 0.24), sx1 - x0, y1 - y0 - 0.24, fc=NAVY, ec="none", zorder=2))
    ax.add_patch(Circle((0.24, 3.83), 0.06, fc="none", ec="#7db4f5", lw=1.2, zorder=3))
    ax.text(0.36, 3.86, "Health & Fitness", color=WHITE, fontsize=7, fontweight="bold", va="center", zorder=3)
    ax.text(0.36, 3.71, "Tracker", color="#8a96a6", fontsize=6, va="center", zorder=3)
    items = ["Dashboard", "Calendar", "Log Activity", "Exercises", "Meals", "Search", "Goals", "Progress Charts",
             "Reports", "Settings"]
    for i, item in enumerate(items):
        y = 3.47 - i * 0.205
        if i == 0:
            ax.add_patch(Rectangle((x0, y - 0.095), sx1 - x0, 0.19, fc="#26364b", ec="none", zorder=3))
            ax.add_patch(Rectangle((x0, y - 0.095), 0.035, 0.19, fc="#7db4f5", ec="none", zorder=4))
        ax.add_patch(Rectangle((0.17, y - 0.035), 0.07, 0.07, fc="none", ec=WHITE if i == 0 else "#c9d1db", lw=0.6,
                               zorder=4))
        ax.text(0.31, y, item, color=WHITE if i == 0 else "#c9d1db", fontsize=6, va="center", zorder=4,
                fontweight="bold" if i == 0 else "normal")
        ax.text(sx1 - 0.06, y, f"Ctrl+{(i + 1) % 10}", color="#8f9bab", fontsize=5, va="center", ha="right", zorder=4)
    ax.text(0.17, 0.98, "Help  (F1)", color="#c9d1db", fontsize=6, va="center", zorder=4)
    ax.text(0.17, 0.62, "Today\n1,198 kcal eaten · 533 burned", color="#c9d1db", fontsize=5.3, va="center", zorder=3,
            linespacing=1.3)
    # status bar
    ax.add_patch(Rectangle((x0, y0), x1 - x0, 0.24, fc="#eef1f5", ec="none", zorder=2))
    ax.text(0.18, y0 + 0.12, "Ready", color=MUTED, fontsize=6, va="center", zorder=3)
    ax.text(x1 - 0.1, y0 + 0.12, "Database: fitness_tracker.db", color=MUTED, fontsize=6, va="center", ha="right",
            zorder=3)
    # page header: icon tile, title, purpose line, secondary + primary action
    cx0, cx1 = 1.36, x1 - 0.14
    ax.add_patch(FancyBboxPatch((cx0, 3.62), 0.3, 0.3, boxstyle="round,pad=0,rounding_size=0.04", fc=ACCENT_LIGHT,
                                ec="none", zorder=3))
    ax.add_patch(Rectangle((cx0 + 0.09, 3.71), 0.12, 0.12, fc="none", ec=ACCENT, lw=0.9, zorder=4))
    ax.text(cx0 + 0.4, 3.85, "Section title", fontsize=10, fontweight="bold", color=TEXT, va="center")
    ax.text(cx0 + 0.4, 3.66, "One line that says what this section is for", fontsize=6.3, color=MUTED, va="center")
    for text, w_, fill, edge, ink in (("Quick Log", 0.6, ACCENT, ACCENT, WHITE),
                                      ("Log a meal", 0.62, WHITE, BORDER, TEXT)):
        bx = cx1 - w_ if text == "Quick Log" else cx1 - 0.6 - 0.07 - w_
        ax.add_patch(FancyBboxPatch((bx, 3.72), w_, 0.2, boxstyle="round,pad=0,rounding_size=0.03", fc=fill, ec=edge,
                                    lw=0.7, zorder=3))
        ax.text(bx + w_ / 2, 3.82, text, fontsize=5.6, color=ink, ha="center", va="center", zorder=4,
                fontweight="bold")

    def card(x, y_top, w, h, title):
        ax.add_patch(FancyBboxPatch((x, y_top - h), w, h, boxstyle="round,pad=0,rounding_size=0.04", fc=WHITE,
                                    ec="#dfe3e8", lw=0.8, zorder=3))
        if title:
            ax.text(x + 0.1, y_top - 0.14, title, fontsize=6.3, fontweight="bold", color=TEXT, va="center", zorder=4)

    # four stat cards with goal progress
    cw = (cx1 - cx0 - 0.3) / 4
    for i, (title, value, fill) in enumerate((("Calories burned", "533 kcal", 1.0), ("Calories eaten", "1,198 kcal", 0.54),
                                              ("Net calories", "+665 kcal", 0.0), ("Exercise minutes", "45 min", 0.95))):
        x = cx0 + i * (cw + 0.1)
        card(x, 3.45, cw, 0.66, "")
        ax.text(x + 0.08, 3.32, title, fontsize=5.3, color=MUTED, va="center", zorder=4)
        ax.text(x + 0.08, 3.14, value, fontsize=8, fontweight="bold", color=TEXT, va="center", zorder=4)
        bar(ax, x + 0.08, 2.9, cw - 0.16, h=0.05, color="#e7eaee")
        if fill:
            bar(ax, x + 0.08, 2.9, (cw - 0.16) * fill, h=0.05, color="#0aac23" if i == 0 else ACCENT)
    # two cards: a table and a goal list
    half = (cx1 - cx0 - 0.1) / 2
    card(cx0, 2.67, half, 1.5, "Recent activity")
    tx0, tx1 = cx0 + 0.08, cx0 + half - 0.08
    ax.add_patch(Rectangle((tx0, 2.27), tx1 - tx0, 0.15, fc="#eef1f5", ec="none", zorder=4))
    for r in range(3):
        y = 2.12 - r * 0.18
        if r % 2:
            ax.add_patch(Rectangle((tx0, y - 0.09), tx1 - tx0, 0.18, fc="#f7f9fb", ec="none", zorder=4))
        for jx, length in ((0.0, 0.22), (0.35, 0.4), (0.95, 0.28), (1.4, 0.12)):
            bar(ax, tx0 + 0.05 + jx * (half - 0.2) / 1.6, y, length * (half - 0.2) / 1.6, color="#cfd6de")
    card(cx0 + half + 0.1, 2.67, half, 1.5, "Goals")
    for r in range(3):
        y = 2.3 - r * 0.36
        bar(ax, cx0 + half + 0.2, y, 0.6, color="#cfd6de")
        bar(ax, cx0 + half + 0.2, y - 0.12, half - 0.2, h=0.05, color="#e7eaee")
        bar(ax, cx0 + half + 0.2, y - 0.12, (half - 0.2) * (0.9 - r * 0.25), h=0.05, color=ACCENT)
    # chart card below
    card(cx0, 1.07, cx1 - cx0, 0.72, "Calories burned, last 7 days")
    for k, height in enumerate((0.2, 0.32, 0.12, 0.38, 0.26, 0.3, 0.4)):
        ax.add_patch(Rectangle((cx0 + 0.35 + k * 0.38, 0.42), 0.16, height, fc="#257de0", ec="none", zorder=4))
    # toast in the bottom-right corner
    ax.add_patch(FancyBboxPatch((cx1 - 1.5, 0.38), 1.5, 0.24, boxstyle="round,pad=0,rounding_size=0.03", fc=NAVY,
                                ec="none", zorder=7))
    ax.add_patch(Rectangle((cx1 - 1.5, 0.38), 0.04, 0.24, fc="#0aac23", ec="none", zorder=8))
    ax.text(cx1 - 1.4, 0.5, "✓ Saved Running: 5.00 km, 355 kcal", fontsize=5.3, color=WHITE, va="center", zorder=8)

    # numbered markers on the wireframe
    marker(ax, sx1, y1 - 0.02, 1)
    marker(ax, cx0 + 0.15, 3.95, 2)
    marker(ax, cx1 - 0.02, 3.95, 3)
    marker(ax, cx1 - 0.02, 3.42, 4)
    marker(ax, cx0 + half - 0.02, 2.64, 5)
    marker(ax, cx1 - 1.5, 0.62, 6)
    marker(ax, 2.45, y0 + 0.12, 7)

    notes = [
        ("Icon sidebar", "ten sections in a fixed order; icons\nonly below 1180 px; tooltips"),
        ("Page header", "icon, title and a one-line\npurpose on every section"),
        ("Actions", "one primary (blue) button;\nothers are outlined"),
        ("Stat cards", "value, caption and goal\nprogress bar"),
        ("Cards", "related controls grouped under\na titled card on the 8 px grid"),
        ("Toast", "non-blocking feedback that\ndisappears after 3.5 s"),
        ("Status bar", "last message left,\ndatabase file right"),
    ]
    ly = 3.95
    for i, (title, text) in enumerate(notes, start=1):
        marker(ax, 4.85, ly, i)
        ax.text(5.03, ly + 0.01, title, fontsize=7.5, fontweight="bold", color=TEXT, va="center")
        ax.text(5.03, ly - 0.12, text, fontsize=6.5, color=MUTED, va="top", linespacing=1.25)
        ly -= 0.56
    save(fig, "wireframe")


# --------------------------------------------------------------------------- flowcharts
def flow_log_exercise() -> None:
    fig, ax = canvas(6.5, 9.5)
    cx = 3.35
    s = Stack(9.4, gap=0.24)
    n1 = Node(ax, cx, s.next(0.5), 3.0, 0.5, "Quick Log or Ctrl+N opens Log Activity;\ntoday and the last exercise are preset", kind="terminal")
    n3 = Node(ax, cx, s.next(0.36), 2.7, 0.36, "Type sets and reps, distance or minutes")
    n4 = Node(ax, cx, s.next(0.74), 2.2, 0.74, "Input valid?\n(checked as you type)", kind="decision")
    n5 = Node(ax, cx, s.next(0.5), 2.7, 0.5, "Estimate of minutes and kcal\n(service.preview_exercise)")
    n7 = Node(ax, cx, s.next(0.74), 2.3, 0.74, "TrackerService\nvalidation passes?", kind="decision")
    n8 = Node(ax, cx, s.next(0.5), 2.7, 0.5, "Body weight = latest weight on or\nbefore the date, else the default")
    n9 = Node(ax, cx, s.next(0.7), 1.8, 0.7, "Duration\nentered?", kind="decision")
    n10 = Node(ax, cx, s.next(0.5), 2.7, 0.5, "Calories = MET × kg × hours\nor kcal per unit × units")
    n11 = Node(ax, cx, s.next(0.66), 3.3, 0.66,
               "One transaction: BEGIN IMMEDIATE\n→ get or create the day → INSERT the entry\n→ COMMIT (ROLLBACK on error)",
               kind="db")
    n12 = Node(ax, cx, s.next(0.5), 2.7, 0.5, "Toast confirms; tables, totals and\nsidebar refresh; the form clears")
    n13 = Node(ax, cx, s.next(0.36), 1.3, 0.36, "Done", kind="terminal")

    e1 = Node(ax, 0.98, n4.y, 1.55, 0.6, "Field turns red;\nthe estimate says\nwhat to type", kind="error", size=8)
    e2 = Node(ax, 0.98, n7.y, 1.55, 0.6, "Message under\nthe field; the\ninput is kept", kind="error", size=8)
    r1 = Node(ax, 5.62, n9.y, 1.7, 0.74, "Estimate minutes:\nsets × reps × s/rep ÷ 60\nor km × min/km", size=8)

    for a, b in ((n1, n3), (n3, n4), (n4, n5), (n7, n8), (n8, n9), (n9, n10), (n10, n11), (n11, n12), (n12, n13)):
        route(ax, a.bottom(), b.top())
    route(ax, n5.bottom(), n7.top())
    label(ax, cx + 0.08, (n5.y - n5.h / 2 + n7.y + n7.h / 2) / 2, "Save exercise (or Enter)")
    label(ax, cx + 0.08, n4.y - n4.h / 2 - 0.1, "yes")
    label(ax, cx + 0.08, n7.y - n7.h / 2 - 0.1, "yes")
    label(ax, cx + 0.08, n9.y - n9.h / 2 - 0.1, "yes")

    route(ax, n4.left(), e1.right())
    label(ax, n4.x - n4.w / 2 - 0.12, n4.y + 0.12, "no", ha="right")
    route(ax, e1.top(), (e1.x, n3.y - 0.07), (n3.x - n3.w / 2, n3.y - 0.07))
    route(ax, n7.left(), e2.right())
    label(ax, n7.x - n7.w / 2 - 0.12, n7.y + 0.12, "no", ha="right")
    route(ax, e2.left(), (0.1, e2.y), (0.1, n3.y + 0.08), (n3.x - n3.w / 2, n3.y + 0.08))
    ax.text(0.1, (e1.y + e2.y) / 2, "fix the input", rotation=90, fontsize=7, color=MUTED, ha="center", va="center",
            zorder=6, bbox=dict(boxstyle="round,pad=0.12", fc=WHITE, ec="none"))

    route(ax, n9.right(), r1.left())
    label(ax, n9.x + n9.w / 2 + 0.1, n9.y + 0.12, "no")
    route(ax, r1.bottom(), (r1.x, n10.y), n10.right())
    save(fig, "flow_log_exercise")


def flow_delete_day() -> None:
    fig, ax = canvas(6.5, 6.5)
    cx, rx = 2.35, 5.3
    s = Stack(6.4, gap=0.24)
    n1 = Node(ax, cx, s.next(0.36), 2.3, 0.36, "Calendar: select a day", kind="terminal")
    n2 = Node(ax, cx, s.next(0.72), 1.9, 0.72, "Day has any\nrecords?", kind="decision")
    n3 = Node(ax, cx, s.next(0.36), 2.3, 0.36, "Click Delete day (red outline)")
    n4 = Node(ax, cx, s.next(0.9), 3.6, 0.9,
              "Confirmation dialog (default button = No)\nDelete everything recorded on Fri, 05 Dec 2026?\n"
              "This removes 3 exercise entries, 4 meals.\nThis cannot be undone.", kind="dialog", size=8)
    n5 = Node(ax, cx, s.next(0.64), 1.5, 0.64, "Answer?", kind="decision")
    n6 = Node(ax, cx, s.next(0.5), 3.2, 0.5, "Transaction: DELETE the daily_logs row;\nON DELETE CASCADE removes its entries",
              kind="db")
    n7 = Node(ax, cx, s.next(0.5), 2.9, 0.5, "Toast says what was removed;\nmarkers, day panel and sidebar refresh")
    end = Node(ax, rx, n7.y, 1.1, 0.36, "End", kind="terminal")
    r1 = Node(ax, rx, n2.y, 1.8, 0.5, "Delete day button\nis disabled", size=8)

    for a, b in ((n1, n2), (n2, n3), (n3, n4), (n4, n5), (n5, n6), (n6, n7)):
        route(ax, a.bottom(), b.top())
    label(ax, cx + 0.08, n2.y - n2.h / 2 - 0.1, "yes")
    label(ax, cx + 0.08, n5.y - n5.h / 2 - 0.1, "Yes")
    route(ax, n2.right(), r1.left())
    label(ax, n2.x + n2.w / 2 + 0.1, n2.y + 0.12, "no")
    route(ax, r1.bottom(), end.top())
    route(ax, n5.right(), (rx, n5.y), head=False)
    ax.add_patch(Circle((rx, n5.y), 0.03, fc=LINE, ec="none", zorder=4))
    label(ax, n5.x + n5.w / 2 + 0.1, n5.y + 0.12, "No: nothing changes")
    route(ax, n7.right(), end.left())
    save(fig, "flow_delete_day")


def flow_startup() -> None:
    fig, ax = canvas(6.5, 8.5)
    cx, rx = 2.45, 5.25
    s = Stack(8.4, gap=0.24)
    n1 = Node(ax, cx, s.next(0.36), 2.0, 0.36, "python main.py", kind="terminal")
    n2 = Node(ax, cx, s.next(0.36), 2.6, 0.36, "Parse --db, --seed and --version")
    n3 = Node(ax, cx, s.next(0.5), 2.6, 0.5, "Set up the rotating log file;\nenable high-DPI on Windows")
    n4 = Node(ax, cx, s.next(0.7), 1.9, 0.7, "matplotlib\ninstalled?", kind="decision")
    n5 = Node(ax, cx, s.next(0.5), 3.0, 0.5, "Open the SQLite file, run schema.sql,\ncheck PRAGMA user_version", kind="db")
    n6 = Node(ax, cx, s.next(0.7), 1.9, 0.7, "Brand-new\ndatabase?", kind="decision")
    n7 = Node(ax, cx, s.next(0.74), 2.2, 0.74, "--seed given and\nno logs yet?", kind="decision")
    n8 = Node(ax, cx, s.next(0.5), 3.0, 0.5, "Create the App window in the saved theme;\nreopen the last section")
    n9 = Node(ax, cx, s.next(0.74), 2.3, 0.74, "Welcome not yet done\nand diary empty?", kind="decision")
    n10 = Node(ax, cx, s.next(0.36), 1.6, 0.36, "mainloop()", kind="terminal")

    r1 = Node(ax, rx, n4.y, 2.1, 0.6, "Show “pip install -r\nrequirements.txt” and exit", kind="error", size=8)
    r2 = Node(ax, rx, n6.y, 2.1, 0.5, "Insert the 12 starter\nexercises", size=8)
    r3 = Node(ax, rx, n7.y, 2.1, 0.5, "Insert 8 weeks of\nsample data", size=8)
    r4 = Node(ax, rx, n9.y, 2.2, 0.66, "Welcome screen: weight,\nthen Skip, sample data or\nShow me around (tour)", size=8)

    for a, b in ((n1, n2), (n2, n3), (n3, n4), (n4, n5), (n5, n6), (n6, n7), (n7, n8), (n8, n9), (n9, n10)):
        route(ax, a.bottom(), b.top())
    label(ax, cx + 0.08, n4.y - n4.h / 2 - 0.1, "yes")
    for node in (n6, n7, n9):
        label(ax, cx - 0.08, node.y - node.h / 2 - 0.1, "no", ha="right")
    route(ax, n4.right(), r1.left())
    label(ax, n4.x + n4.w / 2 + 0.1, n4.y + 0.12, "no")
    for node, branch, nxt in ((n6, r2, n7), (n7, r3, n8), (n9, r4, n10)):
        route(ax, node.right(), branch.left())
        label(ax, node.x + node.w / 2 + 0.1, node.y + 0.12, "yes")
        join_y = (node.y - node.h / 2 + nxt.y + nxt.h / 2) / 2
        route(ax, branch.bottom(), (branch.x, join_y), (cx, join_y), head=False)
        ax.add_patch(Circle((cx, join_y), 0.03, fc=LINE, ec="none", zorder=4))
    save(fig, "flow_startup")


if __name__ == "__main__":
    architecture()
    er_diagram()
    wireframe()
    flow_log_exercise()
    flow_delete_day()
    flow_startup()
