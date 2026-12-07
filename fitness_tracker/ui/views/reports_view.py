"""Reports: weekly and monthly summaries shown in the app and exported to TXT or CSV."""
from __future__ import annotations

import tkinter as tk
from datetime import date, timedelta
from tkinter import ttk

from ...analytics import shift_month
from ...formatting import fmt_kcal, fmt_minutes
from ...reports import PeriodReport, ReportKind, build_report, export_csv, export_text, period_bounds, render_text
from .. import theme
from ..base import BaseView
from ..components import Card, StatCard, button
from ..theme import C, space


class ReportsView(BaseView):
    title = "Reports"
    purpose = "Weekly (Monday to Sunday) and monthly summaries you can save as a text or CSV file."
    icon = "reports"

    def build(self) -> None:
        self.add_action("Export as text", lambda: self._export("txt"), kind="primary",
                        tooltip="Save this report as a text file you can print or share")
        self.add_action("Export as CSV", lambda: self._export("csv"),
                        tooltip="Save this report as a CSV file for a spreadsheet")
        self._report: PeriodReport | None = None
        self.reference = self.service.today()
        page = self.content
        page.columnconfigure(0, weight=1)
        page.rowconfigure(2, weight=1)

        controls = Card(page, padding=(space("lg"), space("md")))
        controls.grid(row=0, column=0, sticky="ew")
        bar = controls.body
        self.kind_var = tk.StringVar(value=ReportKind.WEEKLY.value)
        ttk.Label(bar, text="Report", style="Field.TLabel").pack(side="left", padx=(0, space("sm")))
        for kind in ReportKind:
            ttk.Radiobutton(bar, text=kind.label, value=kind.value, variable=self.kind_var,
                            style="Card.TRadiobutton").pack(side="left", padx=(0, space("md")))
        ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=space("sm"))
        button(bar, "‹ Previous", lambda: self._step(-1), small=True, tooltip="The period before").pack(side="left")
        self.period_label = ttk.Label(bar, text="", style="CardBold.TLabel", anchor="center")
        self.period_label.pack(side="left", padx=space("md"))
        self.next_button = button(bar, "Next ›", lambda: self._step(1), small=True, tooltip="The period after")
        self.next_button.pack(side="left")
        self.current_button = button(bar, "This week", self._current, small=True,
                                     tooltip="Jump back to the current period")
        self.current_button.pack(side="left", padx=(space("sm"), 0))
        self.kind_var.trace_add("write", lambda *_: self.refresh())

        cards = ttk.Frame(page)
        cards.grid(row=1, column=0, sticky="ew", pady=space("md"))
        self.cards: dict[str, StatCard] = {}
        for column, (title, icon, tip) in enumerate((
                ("Calories burned", "flame", "Calories burned by exercise in this period"),
                ("Calories eaten", "meals", "Calories from meals in this period"),
                ("Exercise time", "clock", "Total minutes of exercise in this period"),
                ("Best day", "calendar", "The day you burned the most calories"),
                ("Top exercise", "exercises", "The exercise you logged most often in this period"))):
            card = StatCard(cards, title, icon=icon, tooltip=tip)
            card.grid(row=0, column=column, sticky="nsew",
                      padx=(0 if column == 0 else space("sm") - 2, 0 if column == 4 else space("sm") - 2))
            cards.columnconfigure(column, weight=1, uniform="report")
            self.cards[title] = card

        text_card = Card(page, title="Full report", subtitle="Exactly what the text export contains", icon="reports",
                         padding=(space("xs"), space("xs")))
        text_card.grid(row=2, column=0, sticky="nsew")
        self.text = tk.Text(text_card.body, wrap="none", font=theme.FONT_MONO, bg=C.surface, fg=C.text,
                            insertbackground=C.text, selectbackground=C.accent_soft, selectforeground=C.text,
                            relief="flat", bd=0, padx=space("lg"), pady=space("md"), highlightthickness=0,
                            cursor="arrow", height=12)
        vbar = ttk.Scrollbar(text_card.body, orient="vertical", command=self.text.yview)
        hbar = ttk.Scrollbar(text_card.body, orient="horizontal", command=self.text.xview)
        self.text.configure(yscrollcommand=vbar.set, xscrollcommand=hbar.set, state="disabled")
        self.text.grid(row=0, column=0, sticky="nsew")
        vbar.grid(row=0, column=1, sticky="ns")
        hbar.grid(row=1, column=0, sticky="ew")
        text_card.body.rowconfigure(0, weight=1)
        text_card.body.columnconfigure(0, weight=1)

    # -- period navigation
    @property
    def kind(self) -> ReportKind:
        return ReportKind(self.kind_var.get())

    def _step(self, direction: int) -> None:
        if self.kind is ReportKind.WEEKLY:
            self.reference = self.reference + timedelta(weeks=direction)
        else:
            self.reference = shift_month(self.reference, direction)
        self.refresh()

    def _current(self) -> None:
        self.reference = self.service.today()
        self.refresh()

    # -- content
    def refresh(self) -> None:
        with self.guarded():
            today = self.service.today()
            start, end = period_bounds(self.kind, self.reference)
            next_start = end + timedelta(days=1)
            self.next_button.configure(state="normal" if next_start <= today else "disabled")
            self.current_button.configure(text="This week" if self.kind is ReportKind.WEEKLY else "This month")
            report = build_report(self.service, self.kind, self.reference)
            self._report = report
            self.period_label.configure(text=f"{start:%d %b %Y} – {end:%d %b %Y}")
            self._fill_cards(report)
            self.text.configure(state="normal")
            self.text.delete("1.0", "end")
            self.text.insert("1.0", render_text(report))
            self.text.configure(state="disabled")

    def _fill_cards(self, report: PeriodReport) -> None:
        days = report.elapsed_days
        per_day = f"{days} day{'s' if days != 1 else ''} so far" if not report.complete else f"{days} days"
        self.cards["Calories burned"].set(fmt_kcal(report.total_burned), f"{fmt_kcal(report.avg_burned)} a day")
        self.cards["Calories eaten"].set(fmt_kcal(report.total_consumed), f"{fmt_kcal(report.avg_consumed)} a day")
        self.cards["Exercise time"].set(fmt_minutes(report.total_minutes), f"{report.workouts} workouts, {per_day}")
        best = report.best_day
        self.cards["Best day"].set(f"{best.log_date:%a %d %b}" if best else "–",
                                   f"{fmt_kcal(best.burned)} burned" if best else "no exercise yet")
        frequent = report.most_frequent_exercise
        self.cards["Top exercise"].set(
            frequent.name if frequent else "–",
            f"{frequent.sessions} session{'s' if frequent.sessions != 1 else ''}" if frequent else "no exercise yet")

    def _export(self, fmt: str) -> None:
        report = self._report
        if report is None:
            return
        stem = f"{report.kind.value}_report_{report.start:%Y%m%d}"
        if fmt == "txt":
            path = self.ask_save_path("Export report as text", f"{stem}.txt", ".txt", "Text file")
        else:
            path = self.ask_save_path("Export report as CSV", f"{stem}.csv", ".csv", "CSV file")
        if path is None:
            return
        with self.guarded() as outcome:
            saved = export_text(report, path) if fmt == "txt" else export_csv(report, path)
        if outcome:
            self.notify(f"Report saved to {saved}")

    def on_show(self, **kwargs: object) -> None:
        reference = kwargs.get("reference")
        if isinstance(reference, date):
            self.reference = reference
        self.refresh()
