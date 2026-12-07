"""Start the Health & Fitness Tracker.

Run from the project folder:    python main.py
Visual Studio uses this file as the startup file (see HealthFitnessTracker.pyproj).
Options:                         python main.py --help
"""
import sys

from fitness_tracker.launcher import main

if __name__ == "__main__":
    sys.exit(main())
