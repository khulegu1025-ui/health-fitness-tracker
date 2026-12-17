# Running the Health & Fitness Tracker in Visual Studio

These steps work in Visual Studio 2022 and Visual Studio 2026.

## 1. What you need (one time)

1. **Python 3.10 or newer** from <https://www.python.org/downloads/>. In the installer, tick **Add python.exe to PATH**.
2. **Visual Studio** (Community is free) with two workloads:
   - **Python development**
   - **Data storage and processing** (it adds SQL Server Data Tools, which open the database project)

   Already have Visual Studio? Open **Visual Studio Installer → Modify**, tick both workloads, then **Modify**.
3. **SQL Server** (the free Express edition is enough) with the instance name **SQLEXPRESS**, and
   **SQL Server Management Studio** (SSMS) to look at the data.
4. **ODBC Driver 18 for SQL Server**. SSMS and SQL Server usually install it. To check, open
   **ODBC Data Sources (64-bit) → Drivers**.

No SQL Server? The app still runs: it then keeps your records in a local SQLite file
(see [step 8](#8-without-sql-server)).

## 2. Open the solution

1. Start Visual Studio.
2. Choose **File → Open → Project/Solution…**.
3. Open **`HealthFitnessTracker.sln`** in this folder (the folder that contains `main.py`).

**Solution Explorer** shows two projects:

| Project | What it is |
|---|---|
| **HealthFitnessTracker** (bold, start-up project) | The Python application. The start-up file is `main.py`. |
| **HealthFitnessTracker.Database** | The SQL Server database project: one script per table in `database\Tables`. |

## 3. Create the Python environment (one time)

The app needs **matplotlib** and **pyodbc** (the SQL Server driver for Python). Both are listed in `requirements.txt`.

1. In **Solution Explorer**, right-click **Python Environments → Add Environment…**.
2. Choose **Virtual environment**.
3. Keep the name **`.venv`**, pick Python 3.10 or newer as the base interpreter, and tick
   **Install packages from requirements.txt**.
4. Click **Create**. Wait until the Output window says the packages were installed (about a minute, needs internet).

Make sure `.venv` is shown in **bold** under *Python Environments*: that means it is the active one.
If it is not bold, right-click it → **Activate Environment**.

Already had a `.venv` from before? Right-click it → **Install from requirements.txt** to add pyodbc.

## 4. Create the database

You need to do this once, and you can choose either way.

**A. Publish the database project (recommended)**

1. In Solution Explorer, right-click **HealthFitnessTracker.Database → Publish…**.
2. Click **Load Profile** and choose **`database\HealthFitnessTracker.Database.publish.xml`**.
   It targets the server `.\SQLEXPRESS` and the database **HealthFitnessTracker**, using Windows authentication.
3. Click **Publish**. The *Data Tools Operations* window says **Publish completed successfully**.

**B. Let the app do it**

Just run the app (step 6). On the first start it creates the **HealthFitnessTracker** database and
all of its tables by itself.

To create it by hand in SSMS instead, open **`database\create_database.sql`** and press **Execute**.

## 5. Connect to the database in Visual Studio

1. Open **View → SQL Server Object Explorer**.
2. Click **Add SQL Server** (the plug icon with a plus sign).
3. Enter the server name **`.\SQLEXPRESS`**, keep **Windows Authentication**, and tick
   **Trust Server Certificate**. Click **Connect**.
4. Expand **.\SQLEXPRESS → Databases → HealthFitnessTracker → Tables**.
5. Right-click a table such as **dbo.exercises → View Data** to see the records.

**Server Explorer** works too: **View → Server Explorer → Connect to Database** (the plug icon),
data source **Microsoft SQL Server**, server name **`.\SQLEXPRESS`**, database **HealthFitnessTracker**.

In **SSMS**, connect to **`.\SQLEXPRESS`** with Windows Authentication (tick *Trust server certificate*)
and open **Databases → HealthFitnessTracker → Tables**.

The tables are:

| Table | Contents |
|---|---|
| `exercises` | Your exercise library |
| `daily_logs` | One row per day: body weight and day notes |
| `exercise_entries` | Each logged exercise (linked to a day and an exercise) |
| `meal_entries` | Each logged meal (linked to a day) |
| `goals` | Your goals |
| `app_settings` | Preferences such as the theme and default body weight |
| `schema_info` | The database version used by the app |

## 6. Run the app

- **F5**: run with the debugger.
- **Ctrl+F5**: run without the debugger (starts faster).

The status bar at the bottom of the window shows
**Database: HealthFitnessTracker on .\SQLEXPRESS (SQL Server)**. Everything you log is saved in SQL Server.

On the first start the **welcome screen** appears. Click **Skip** for an empty diary, or
**Explore with sample data** to fill it with 8 weeks of example records.

### Which database is used

The server and database name are in **`database.ini`** (in Solution Explorer, under the Python project):

```ini
[database]
engine = sqlserver
server = .\SQLEXPRESS
database = HealthFitnessTracker
driver =
user =
fallback_to_sqlite = yes
```

| Setting | Meaning |
|---|---|
| `engine` | `sqlserver`, or `sqlite` to always use the local file |
| `server` | The SQL Server instance, for example `.\SQLEXPRESS` or `localhost` |
| `database` | The database name |
| `driver` | Empty picks the newest installed ODBC driver |
| `user` | Empty uses Windows authentication. For SQL authentication, enter the login here and put the password in the environment variable `FITNESS_TRACKER_SQL_PASSWORD` |
| `fallback_to_sqlite` | `yes` opens the local SQLite file (with a message) when SQL Server cannot be reached |

### Optional: start with a different database or with sample data

1. Right-click the project **HealthFitnessTracker** → **Properties** → **Debug**.
2. In **Script Arguments**, type one of these:

| Script Arguments | What it does |
|---|---|
| *(empty)* | Your normal diary in SQL Server |
| `--database HealthFitnessTrackerDemo --seed` | A separate SQL Server database filled with 8 weeks of sample data |
| `--import-sqlite data\fitness_tracker.db` | Copies an older SQLite diary into the empty SQL Server database, then starts |
| `--sqlite` | Uses the local SQLite file `data\fitness_tracker.db` instead of SQL Server |
| `--db data\test.db` | Uses a separate SQLite test file (delete the file to start over) |

3. Save (**Ctrl+S**) and press **F5**.

*File → Back up database…* (Ctrl+B) saves a complete copy of the SQL Server data as one SQLite file.

## 7. Run the tests

1. Open **Test → Test Explorer**.
2. Click **Run All Tests**. The project is set up for `unittest`; all 194 tests should pass.

The tests use an in-memory SQLite database, plus a throw-away SQL Server database called
**HealthFitnessTracker_Test** for the SQL Server tests. Your real data is never touched.
If SQL Server is not running, the SQL Server tests are skipped.

## 8. Without SQL Server

If SQL Server is not installed or not running, the app shows a short message and keeps your records in
`data\fitness_tracker.db` (one SQLite file) instead. To use SQLite on purpose, set `engine = sqlite` in
`database.ini` or start with `--sqlite`.

## 9. If something goes wrong

| Problem | Fix |
|---|---|
| `No module named 'matplotlib'` | The `.venv` environment is not active or has no packages. In *Python Environments*, right-click `.venv` → **Activate Environment**, then right-click it → **Install from requirements.txt**. |
| "SQL Server is not available, so your records are kept in the local SQLite file" | SQL Server is not running. Open **Services** (or *SQL Server Configuration Manager*), start **SQL Server (SQLEXPRESS)**, then restart the app. Check that `server` in `database.ini` matches your instance name. |
| "The pyodbc package is missing" | Right-click `.venv` → **Install from requirements.txt**. |
| "No ODBC driver for SQL Server is installed" | Install **ODBC Driver 18 for SQL Server** from Microsoft. |
| "Login failed" | Your Windows account has no access to the server. In SSMS, add it under **Security → Logins**, or use SQL authentication (`user` in `database.ini`). |
| The **HealthFitnessTracker.Database** project shows *(incompatible)* | Add the **Data storage and processing** workload in Visual Studio Installer. The app itself does not need this project to run. |
| No *Python Environments* node or Python options | The **Python development** workload is missing; add it in Visual Studio Installer. |
| No Python interpreter to choose | Install Python from python.org, then restart Visual Studio. |
| Tests do not appear in Test Explorer | Build once (**Ctrl+Shift+B**) or click the refresh button in Test Explorer. |

## Without Visual Studio

Double-click **`run.bat`**. It creates the environment on the first start and then opens the app.
More options are in [README.md](README.md).
