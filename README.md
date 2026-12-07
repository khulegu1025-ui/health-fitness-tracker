# Health & Fitness Tracker

An offline desktop diary for workouts, meals, body weight and goals, written in Python with
**Tkinter**, **SQLite** and **matplotlib**. Everything stays on your computer: no account, no
internet connection, no cloud.

<!-- After publishing on GitHub, replace YOUR-USERNAME below and uncomment the badge:
[![tests](https://github.com/YOUR-USERNAME/health-fitness-tracker/actions/workflows/tests.yml/badge.svg)](https://github.com/YOUR-USERNAME/health-fitness-tracker/actions/workflows/tests.yml)
-->

![Dashboard](docs/screenshots/dashboard.png)

## Features

- **Ten sections in a fixed order:** Dashboard, Calendar, Log Activity, Exercises, Meals,
  Search, Goals, Progress Charts, Reports and Settings. Each one opens with a heading, a
  one-line purpose and one primary action, and has a shortcut (Ctrl+1 … Ctrl+9, Ctrl+0).
- **Dashboard.** Today's four key numbers (calories burned, calories eaten, net calories,
  exercise minutes) with goal progress, a **Quick Log** button, your last three workouts and
  a 7-day chart.
- **Your own exercise library.** Create exercises tracked by reps, distance or duration.
  Calories come from a **MET value** (`MET × body weight kg × hours`) or a fixed
  **calories per unit** (per rep, per km or per minute). Twelve common exercises are added on first run.
- **Log Activity.** Log exercises and meals (with optional protein, carbs and fat), body weight
  and notes for any day. Minutes and calories are worked out for you, with a live estimate
  as you type. The last exercise you used and the meal type for the time of day are filled in.
- **Calendar.** A month view with a marker for each kind of record (exercise, meals, weight or
  notes). Click a day to see its details in the side panel, then edit or delete from there.
- **Full create / read / update / delete** for exercises, exercise entries, meals, goals
  and whole days. Deletes are the only actions that ask for confirmation.
- **Meals and Search** filter as you type, by text, date range and type.
- **Goals.** Daily calories burned, weekly exercise minutes, target body weight and a
  daily calorie limit. Each has a progress bar and a status shown by icon, word and colour:
  *achieved*, *on track*, *behind* or *no data*.
- **Progress Charts.** Calories burned per day, weekly exercise minutes, calories in vs. out and
  body weight trend, in the app's colours. All have labelled axes, hover tooltips, a table view
  and PNG export, and resize with the window.
- **Reports.** Weekly and monthly summaries in the app, with export to TXT and CSV.
- **Easy to learn.** A welcome screen on first start (Skip, sample data or a guided tour),
  an in-app help guide (F1) with the keyboard shortcuts, tooltips on icons, hints under fields,
  and a short message (toast) after every save instead of a dialog to close.
- **Light and dark themes** (Settings or *View* menu). All text meets WCAG AA contrast (4.5:1)
  in both. The window works down to **1024 × 700**; below 1,180 px the sidebar shows icons only.
- **Data safety.** Foreign keys, CHECK constraints, transactions, input validation with
  messages under the field, one-click database backup and an error log.

| Calendar | Log Activity |
|---|---|
| ![Calendar](docs/screenshots/calendar.png) | ![Log Activity](docs/screenshots/log_entry.png) |
| **Progress Charts** | **Reports** |
| ![Progress Charts](docs/screenshots/charts.png) | ![Reports](docs/screenshots/reports.png) |
| **Dark theme** | **Small window (1024 × 700)** |
| ![Dark theme](docs/screenshots/dark_dashboard.png) | ![Small window](docs/screenshots/compact_dashboard.png) |

More screenshots are in [docs/screenshots](docs/screenshots).

## Requirements

- **Python 3.10 or newer.** The tests were run on 3.11 and 3.13; the GitHub workflow also covers 3.10 and 3.12.
  Tkinter and SQLite are part of the standard Python installer for Windows and macOS.
- **matplotlib** (installed from [requirements.txt](requirements.txt)).
- On Linux, Tkinter is a separate package: `sudo apt install python3-tk` (Debian/Ubuntu)
  or `sudo dnf install python3-tkinter` (Fedora).

## Download

**With Git:**

```powershell
git clone https://github.com/YOUR-USERNAME/health-fitness-tracker.git
```

```powershell
cd health-fitness-tracker
```

**Without Git:** on the GitHub page click **Code → Download ZIP**, then unzip it.
Make sure you open the folder that contains `main.py`. GitHub ZIPs often contain one
extra folder level.

## Run it

### Easiest: one-click start

- **Windows:** double-click **`run.bat`** (or run `.\run.bat` in a terminal).
- **macOS / Linux:** run `sh run.sh` in a terminal (this works even if the file is not marked as executable).

The first start creates a virtual environment in `.venv` and installs the requirements.
That takes a minute and needs an internet connection. Later starts open the app straight away.
Extra arguments are passed through, for example `run.bat --db data\demo.db --seed`.

### From the command line

Windows (PowerShell):

```powershell
py -3 -m venv .venv
```

```powershell
.\.venv\Scripts\Activate.ps1
```

```powershell
python -m pip install -r requirements.txt
```

```powershell
python main.py
```

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

If PowerShell refuses to run `Activate.ps1`, skip activation. Instead run
`.\.venv\Scripts\python.exe main.py` (and `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`).

`python -m fitness_tracker` works too.

### In Visual Studio 2022

1. Install the **Python development** workload (Visual Studio Installer → *Modify*).
2. Open **`HealthFitnessTracker.sln`** (*File → Open → Project/Solution*).
3. In *Solution Explorer*, right-click **Python Environments → Add Environment…**.
   Choose *Virtual environment*, keep the name `.venv`, and tick
   *Install packages from requirements.txt*.
4. Press **F5** (debug) or **Ctrl+F5** (run without debugging). The start-up file is `main.py`.
5. To pass options such as `--seed`, open the project's *Properties → Debug → Script Arguments*.
6. Tests appear in **Test → Test Explorer**. The project is set up for `unittest`.

Visual Studio Code also works: open the folder, pick the `.venv` interpreter, and run `main.py`.

### Command-line options

| Option | Meaning |
|---|---|
| `--db PATH` | Use another database file (created if missing). |
| `--seed` | Fill an **empty** database with eight weeks of sample data. |
| `--version` | Print the version and exit. |
| `-h`, `--help` | Show help. |

The environment variable `FITNESS_TRACKER_DB` also selects the database file.

## Try it with sample data

Keep your real diary separate from the demo data:

```powershell
python main.py --db data/demo.db --seed
```

On first start the welcome screen offers **Explore with sample data**. You can also use
*File → Load sample data* or the button in *Settings → Your data*. The sample data is only added to an
empty database, so it never mixes with real entries.

The welcome screen appears once. To see it again, or to take the seven-step guided tour, use
*Help → Show the welcome screen* / *Take the tour*, or the buttons in *Settings → Getting started*.

## Where your data lives

| Folder | Contents |
|---|---|
| `data/fitness_tracker.db` | Your diary (one SQLite file). Back it up with *File → Back up database…* (Ctrl+B). |
| `exports/` | Default folder for TXT, CSV and PNG exports. |
| `logs/fitness_tracker.log` | Error log (rotated at 1 MB). |

All three folders are created when needed and are listed in [.gitignore](.gitignore), so
personal data never ends up in the repository.

## Keyboard shortcuts

| Keys | Action |
|---|---|
| Ctrl+1 … Ctrl+9, Ctrl+0 | Open a section in sidebar order: Dashboard, Calendar, Log Activity, Exercises, Meals, Search, Goals, Progress Charts, Reports; Ctrl+0 is Settings |
| Ctrl+N | Start a new entry in the current section (on the Dashboard: Quick Log) |
| Enter | Save the form you are typing in |
| Esc | Cancel: clear the form or close the dialog |
| Ctrl+L | Log Activity for today |
| Ctrl+F | Search |
| Ctrl+B | Back up the database |
| F1 | Open the help guide |
| F5 | Refresh the current section |
| Ctrl+Q | Quit |
| ◀ ▶ or Up / Down in a date field | Previous / next day (▾ opens a calendar) |
| Click a table heading | Sort by that column |
| Double-click / Enter in a table | Edit the row |
| Arrows, Page Up / Down in the calendar | Move the selection, change the month |

The same list is in the app under *Help → Keyboard shortcuts*.

## How calories are calculated

| Exercise setting | Calories | Minutes when no duration is entered |
|---|---|---|
| Reps, MET | MET × kg × hours | sets × reps × seconds-per-rep ÷ 60 |
| Distance, MET | MET × kg × hours | km × minutes-per-km |
| Duration, MET | MET × kg × hours | (entered) |
| Any, per unit | kcal-per-unit × reps, km or minutes | as above |

The body weight used is the latest weight logged on or before that day. If none is logged, the
default body weight from *Settings → Profile* (70 kg until changed) is used. MET values of the
starter exercises come from the *Compendium of Physical Activities*. They are typical values, not medical advice.

## Run the tests

```powershell
python -m unittest -v
```

The suite has 168 tests covering validation, calculations, the database, services, analytics,
reports, charts, saved preferences, the design tokens (including colour contrast in both themes) and
the user interface. The interface tests open the real window, check every section at 1024 × 700 and
walk through the five usability tasks; they skip themselves when no display is available. GitHub Actions
([.github/workflows/tests.yml](.github/workflows/tests.yml)) runs the suite on Windows and Ubuntu
with Python 3.10 to 3.13.

## Project structure

```
health-fitness-tracker/
├── main.py                      start the app (python main.py)
├── requirements.txt             matplotlib
├── run.bat / run.sh             one-click start (creates .venv on first run)
├── HealthFitnessTracker.sln     Visual Studio solution
├── HealthFitnessTracker.pyproj  Visual Studio Python project
├── fitness_tracker/
│   ├── schema.sql               database schema (tables, constraints, indexes)
│   ├── seed.py                  starter exercises and optional sample data
│   ├── config.py                file locations, defaults, validation limits
│   ├── models.py                dataclasses and enums
│   ├── errors.py                AppError hierarchy with user-friendly messages
│   ├── validation.py            input parsing and range checks
│   ├── calculations.py          calorie and minute formulas (pure functions)
│   ├── db.py                    SQLite connection, schema set-up, transactions
│   ├── repositories.py          all SQL (parameterised queries only)
│   ├── services.py              TrackerService: business logic used by the UI
│   ├── analytics.py             goal status, streaks, period maths
│   ├── reports.py               weekly/monthly reports, TXT/CSV export
│   ├── charts.py                matplotlib chart builders (use the app's palette)
│   ├── formatting.py            numbers and dates as display text
│   ├── launcher.py              command-line options, logging, start-up
│   └── ui/
│       ├── app.py               main window, sidebar, menus, shortcuts, toasts
│       ├── theme.py             design tokens (light/dark palettes, type, spacing), ttk styles, DPI scaling
│       ├── icons.py             line icons drawn on a Canvas (no image files)
│       ├── components.py        Card, PageHeader, FormField, buttons, Toast, Tooltip, empty states
│       ├── widgets.py           DataTable, DateField, MonthGrid, ChartCanvas…
│       ├── forms.py, dialogs.py exercise/meal forms, edit dialogs, date picker
│       ├── onboarding.py        welcome screen and guided tour
│       ├── help.py              Help window (F1): guide, shortcuts, formulas
│       ├── errors_ui.py         error messages and delete confirmations
│       ├── base.py              BaseView shared by all sections
│       └── views/               one module per section (10 sections)
├── tests/                       unittest suite
├── tools/
│   ├── update_vs_project.py     regenerates the .pyproj file list
│   └── make_diagrams.py         redraws the report diagrams in docs/diagrams
└── docs/                        testing notes, contribution log, screenshots, diagrams
```

The layers only talk downwards: **UI → TrackerService → repositories → Database**. Calculations,
analytics, charts and reports are plain functions, so they are tested without a window.
The architecture diagram, database diagram and flowcharts are in [docs/diagrams](docs/diagrams).

## Database schema

```mermaid
erDiagram
    exercises ||--o{ exercise_entries : "used in (RESTRICT)"
    daily_logs ||--o{ exercise_entries : "has (CASCADE)"
    daily_logs ||--o{ meal_entries : "has (CASCADE)"
    exercises {
        int id PK
        text name UK
        text tracking_type "reps | distance | duration"
        text calorie_basis "met | per_unit"
        real met_value
        real calories_per_unit
    }
    daily_logs {
        int id PK
        text log_date UK "YYYY-MM-DD"
        real weight_kg
        text notes
    }
    exercise_entries {
        int id PK
        int daily_log_id FK
        int exercise_id FK
        real duration_min
        real calories_burned
    }
    meal_entries {
        int id PK
        int daily_log_id FK
        text name
        text meal_type
        real calories
    }
    goals {
        int id PK
        text goal_type "one active per type"
        real target_value
        int is_active
    }
    app_settings {
        text key PK "theme_mode, default_weight_kg, ..."
        text value
    }
```

`app_settings` is a small key/value table for preferences: the default body weight, the theme,
the last section and exercise used, and whether the welcome screen has been shown.

The full schema with all constraints is in [fitness_tracker/schema.sql](fitness_tracker/schema.sql).

## Troubleshooting

| Problem | Fix |
|---|---|
| `No module named 'matplotlib'` | Install the requirements into the Python you use: `python -m pip install -r requirements.txt`. |
| `No module named 'tkinter'` (Linux) | `sudo apt install python3-tk` |
| `'python' is not recognized` (Windows) | Install Python from python.org and tick *Add python.exe to PATH*, or use `py -3`. |
| Text looks blurry or too small | The app is DPI-aware; check Windows *Display → Scale*. |
| The sidebar shows only icons | The window is narrower than 1,180 px. Widen it, or hover over an icon to see its name. |
| Hard to read in a dark room | *Settings → Appearance → Dark*, or *View → Dark theme*. |
| "The database is busy or read-only" | Close other copies of the app, or move the project out of a read-only folder. |
| Something else went wrong | Look in `logs/fitness_tracker.log`. |

## For developers

- After adding or removing files, run `python tools/update_vs_project.py` to refresh the Visual
  Studio project file list.
- Style: PEP 8 with 120-character lines (see [setup.cfg](setup.cfg)), type hints and docstrings throughout.
- The schema version is stored in `PRAGMA user_version`. A newer database is refused rather than damaged.
- Colours, fonts, spacing and sizes come only from the design tokens in `fitness_tracker/ui/theme.py`.
  Add a colour to both palettes there; `tests/test_theme.py` checks every text and outline pair for
  WCAG AA contrast in both themes.
- `python tools/make_diagrams.py docs/diagrams` redraws the report's diagrams (architecture, database,
  window layout and flowcharts) as PNG files.

### Publishing to GitHub

```powershell
git init
```

```powershell
git add .
```

```powershell
git update-index --chmod=+x run.sh
```

```powershell
git commit -m "Health & Fitness Tracker 1.1.0"
```

```powershell
git branch -M main
```

```powershell
git remote add origin https://github.com/YOUR-USERNAME/health-fitness-tracker.git
```

```powershell
git push -u origin main
```

[.gitattributes](.gitattributes) keeps Windows line endings for `.bat`, `.sln` and `.pyproj`
and Unix line endings for `run.sh`, so the scripts work after cloning on any system.
The `update-index --chmod=+x` step marks `run.sh` as executable, because Windows does not record
that by itself. Without it, macOS and Linux users can still start the app with `sh run.sh`. The test
workflow starts automatically on the first push.

## Documentation

- [Testing notes](docs/TESTING.md)
- [Contribution log](docs/CONTRIBUTION_LOG.md)

## License

[MIT](LICENSE). You are free to use, change and share this project.
