"""Health & Fitness Tracker: an offline desktop app built with Tkinter and SQLite.

Package layout (each layer only talks to the layer directly below it)::

    ui/                 Tkinter main window, views, forms and dialogs
    services.py         business-logic facade used by the UI
    analytics.py        goal evaluation, streaks and date-period maths (pure)
    reports.py          weekly / monthly summary reports and TXT/CSV export
    charts.py           matplotlib figure builders (pure, testable without Tk)
    repositories.py     every SQL statement (parameterised queries only)
    db.py, schema.sql   SQLite connection, schema creation and transactions
"""

APP_NAME = "Health & Fitness Tracker"
__version__ = "1.1.0"
