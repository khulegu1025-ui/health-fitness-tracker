# Running the Health & Fitness Tracker in Visual Studio 2022

## 1. What you need (one time)

1. **Python 3.10 or newer** from <https://www.python.org/downloads/>. In the installer, tick **Add python.exe to PATH**.
2. **Visual Studio 2022** (Community is free) with the **Python development** workload.
   Already have Visual Studio? Open **Visual Studio Installer → Modify**, tick **Python development**, then **Modify**.

## 2. Open the project

1. Start Visual Studio.
2. Choose **File → Open → Project/Solution…**.
3. Open **`HealthFitnessTracker.sln`** in this folder (the folder that contains `main.py`).

The project opens in **Solution Explorer**. The start-up file is already set to `main.py`.

## 3. Create the Python environment (one time)

The app needs **matplotlib**, which is listed in `requirements.txt`.

1. In **Solution Explorer**, right-click **Python Environments → Add Environment…**.
2. Choose **Virtual environment**.
3. Keep the name **`.venv`**, pick Python 3.10 or newer as the base interpreter, and tick
   **Install packages from requirements.txt**.
4. Click **Create**. Wait until the Output window says the packages were installed (about a minute, needs internet).

Make sure `.venv` is shown in **bold** under *Python Environments*: that means it is the active one.
If it is not bold, right-click it → **Activate Environment**.

## 4. Run the app

- **F5**: run with the debugger.
- **Ctrl+F5**: run without the debugger (starts faster).

On the first start the **welcome screen** appears. Click **Skip** for an empty diary, or
**Explore with sample data** to fill it with 8 weeks of example records.

Your diary is saved in `data\fitness_tracker.db` inside this folder.

### Optional: start with a separate diary or with sample data

1. Right-click the project **HealthFitnessTracker** → **Properties** → **Debug**.
2. In **Script Arguments**, type one of these:

| Script Arguments | What it does |
|---|---|
| `--db data\test.db` | Uses a separate, empty test diary (delete the file to start over) |
| `--db data\demo.db --seed` | Uses a demo diary filled with 8 weeks of sample data |
| *(empty)* | Your normal diary |

3. Save (**Ctrl+S**) and press **F5**.

## 5. Run the tests

1. Open **Test → Test Explorer**.
2. Click **Run All Tests**. The project is set up for `unittest`; all 168 tests should pass.

## 6. If something goes wrong

| Problem | Fix |
|---|---|
| `No module named 'matplotlib'` | The `.venv` environment is not active or has no packages. In *Python Environments*, right-click `.venv` → **Activate Environment**, then right-click it → **Install from requirements.txt**. |
| No *Python Environments* node or Python options | The **Python development** workload is missing; add it in Visual Studio Installer. |
| No Python interpreter to choose | Install Python from python.org, then restart Visual Studio. |
| "The database is busy" | Another copy of the app is open. Close it and press F5 again. |
| Tests do not appear in Test Explorer | Build once (**Ctrl+Shift+B**) or click the refresh button in Test Explorer. |

## Without Visual Studio

Double-click **`run.bat`**. It creates the environment on the first start and then opens the app.
More options are in [README.md](README.md).
