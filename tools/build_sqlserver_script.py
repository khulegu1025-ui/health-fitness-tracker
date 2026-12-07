"""Write database/create_database.sql from the table scripts in database/Tables.

Open the result in SQL Server Management Studio and press Execute to create the
HealthFitnessTracker database by hand. Run this script after changing a table:

    python tools/build_sqlserver_script.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fitness_tracker.config import DEFAULT_SQLSERVER_DATABASE
from fitness_tracker.db_sqlserver import create_database_script

OUTPUT = ROOT / "database" / "create_database.sql"


def main() -> None:
    OUTPUT.write_text(create_database_script(DEFAULT_SQLSERVER_DATABASE), encoding="utf-8")
    print(f"Wrote {OUTPUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
