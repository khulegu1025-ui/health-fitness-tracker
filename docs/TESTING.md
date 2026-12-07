# Testing Notes: Health & Fitness Tracker

This document describes how the application is tested. It covers the automated test suite, the test cases with expected and actual results (normal, invalid and edge cases, plus database operations), and a checklist for manual testing of the interface.

## 1. How to run the tests

```powershell
python -m unittest -v
```

- Run the command from the project folder (the folder that contains `main.py`), inside the virtual environment that has `matplotlib` installed.
- **Visual Studio:** *Test → Test Explorer → Run All*. The project is set up for `unittest` with the pattern `test_*.py`.
- **GitHub:** [.github/workflows/tests.yml](../.github/workflows/tests.yml) runs the suite on every push and pull request. It covers Windows and Ubuntu with Python 3.10, 3.11, 3.12 and 3.13. On Ubuntu the GUI tests run under a virtual display (`xvfb`).
- The GUI tests in `tests/test_ui.py` open the real Tk window for a moment, with the welcome screen and pop-ups replaced by recorded answers. If no display is available they are **skipped**, not failed.
- Every test uses its own temporary or in-memory database, or the throw-away SQL Server database `HealthFitnessTracker_Test`. Running the tests never touches your diary.

## 2. Automated test summary

Last run: Windows 11, Python 3.13.7, **192 tests, 0 failures, 0 errors** (version 1.1.0; version 1.0.0 had 126).
The suite was also run a second time against SQL Server 2025 Express (`FITNESS_TRACKER_TEST_SQLSERVER`): 192 tests, 0 failures.
The GitHub workflow also covers Python 3.10 and 3.12 on Windows and Ubuntu; it starts with the first push to GitHub.

| Module | Tests | What it covers |
|---|---:|---|
| `tests/test_validation.py` | 19 | Parsing numbers, whole numbers, dates and text; field names in messages; inclusive limits |
| `tests/test_calculations.py` | 10 | MET formula; duration estimates from reps and pace; per-unit calories; heavier person burns more |
| `tests/test_database.py` | 14 | Schema creation; foreign keys; CHECK constraints; one active goal per type; cascade; commit, rollback, nested transactions; backup |
| `tests/test_services.py` | 45 | Exercise library, entries, meals, days, body weight, recalculation, search, goals |
| `tests/test_analytics.py` | 17 | Week and month bounds, leap years, streaks, all goal status rules |
| `tests/test_reports.py` | 12 | Weekly and monthly totals, averages, highlights, goal results, TXT and CSV export |
| `tests/test_charts.py` | 4 | All four charts with data, with no data, with one point, PNG export |
| `tests/test_preferences.py` (new) | 15 | Saved preferences in `app_settings`: theme, welcome-screen flag, last exercise, recent activity; unknown keys and overlong values refused; values survive reopening |
| `tests/test_theme.py` (new) | 9 | Design tokens: both palettes complete, WCAG AA contrast for text (4.5:1) and outlines (3:1), 8 px spacing grid, minimum window size, no colours or fonts hard-coded outside `theme.py` |
| `tests/test_ui.py` | 23 | 18 interface tests (every section's header and primary action, inline errors, toasts, Ctrl+N, theme switch, welcome screen, tour, help, empty states, 1024 × 700) and 5 usability walkthrough tasks |
| `tests/test_sqlserver.py` (new) | 24 | T-SQL translation of `LIMIT`, `COLLATE NOCASE` and named parameters; table scripts match the SQLite columns; `create_database.sql` is up to date; on a live server: tables and filtered index, insert ids, unique names, foreign keys, cascade, one active goal, rollback, wildcard search, backup to SQLite and import |
| **Total** | **192** | |

## 3. Test cases

Legend for the **Type** column:
- **N**: normal use.
- **I**: invalid input.
- **E**: edge or boundary case.
- **D**: database operation or integrity.
- **S**: security.

Legend for the **How** column:
- An automated test is named as `module.test_name`.
- *Manual* means the case was checked by hand in the running application.

### 3.1 Exercise library

| ID | Type | Input / steps | Expected result | Actual | How |
|---|---|---|---|---|---|
| EX-01 | N | Create "Burpees", reps, MET 8.0, 2 s/rep | Saved and listed. Appears in the Log Activity picker. | Pass | `test_services.test_create_and_update` |
| EX-02 | I | Name empty / MET empty for a MET exercise | "Exercise name is required." / MET value required | Pass | `test_services.test_required_fields` |
| EX-03 | I | MET = -1 or 99 | Rejected with a range message | Pass | `test_services.test_negative_and_absurd_met_values_are_rejected` |
| EX-04 | D | Create "running" when "Running" exists | "An exercise named 'Running' already exists…" | Pass | `test_services.test_duplicate_names_are_rejected_case_insensitively` |
| EX-05 | D | Delete an exercise with no entries | Deleted after confirmation | Pass | `test_services.test_unused_exercise_can_be_deleted` |
| EX-06 | D | Delete "Running" while entries use it | Refused: "'Running' is used by N logged entries. Delete or change those entries first." | Pass | `test_services.test_used_exercise_cannot_be_deleted` |
| EX-07 | D | Change tracking type of a used exercise | Refused: create a new exercise instead | Pass | `test_services.test_tracking_type_cannot_change_once_used` |
| EX-08 | D | Change Running MET 9.8 → 10.0 with *Update past entries if the calorie rule changes* ticked | Past running entries get new calories | Pass | `test_services.test_changing_met_value_and_recalculating` |
| EX-09 | E | Delete an exercise that was removed meanwhile | "not found" message, no crash | Pass | `test_services.test_deleting_a_missing_exercise` |
| EX-10 | D | Database refuses a MET exercise without MET value | CHECK constraint fails | Pass | `test_database.test_met_exercise_needs_a_met_value` |

### 3.2 Logging exercises

| ID | Type | Input / steps | Expected result | Actual | How |
|---|---|---|---|---|---|
| LE-01 | N | Running 2.5 km, 6 min/km, MET 9.8, 70 kg, no duration | 15 min (estimated), 171.5 kcal | Pass | `test_calculations.test_run_2_5_km_estimates_minutes_from_pace` |
| LE-02 | N | Push-ups 4 sets × 10 reps, 3 s/rep, MET 3.8, 70 kg | 2 min, 8.9 kcal | Pass | `test_calculations.test_10_push_ups_x_4_sets` |
| LE-03 | N | Plank 3 minutes, MET 3.8, 60 kg | 3 min (entered), 11.4 kcal | Pass | `test_calculations.test_plank_for_3_minutes` |
| LE-04 | N | MET formula: MET 8, 70 kg, for 60 min and for 30 min | 560 kcal and 280 kcal | Pass | `test_calculations.test_met_formula` |
| LE-04b | N | Running 5 km after logging a weight of 72 kg | 30 min, 352.8 kcal (9.8 × 72 × 0.5) | Pass | Manual |
| LE-05 | N | Type a duration for a distance exercise | Entered minutes win over the estimate | Pass | `test_calculations.test_entered_duration_overrides_the_estimate` |
| LE-06 | N | Jumping jacks 3 × 50 at 0.2 kcal/rep, 1 s/rep | 30 kcal (per unit × 150 reps), 2.5 min | Pass | `test_calculations.test_calories_per_unit_uses_total_reps` |
| LE-07 | N | Live preview, then save | Saved calories equal the preview | Pass | `test_services.test_preview_matches_saved_entry` |
| LE-08 | N | Log before any weight is recorded | Default weight (70 kg) is used | Pass | `test_services.test_default_weight_is_used_until_a_weight_is_logged` |
| LE-09 | I | Reps "abc" | Message under the field ("Reps must be a number (you entered 'abc').") and a red outline; the input is kept; no pop-up; nothing saved | Pass | `test_ui.test_invalid_input_is_shown_next_to_the_field_and_kept` |
| LE-10 | I | Reps empty for a reps exercise; no distance for a run; no minutes for a plank; no exercise | "Reps are required for 'Push-ups'." and similar | Pass | `test_services.test_missing_required_amounts` |
| LE-11 | E | Reps 0, sets 0, distance 0 or -2, minutes 0 or -5 | "Reps must be greater than zero." / "… cannot be negative." | Pass | `test_services.test_zero_and_negative_values_are_rejected` |
| LE-12 | E | 100 sets × 10,000 reps (≈ 833 hours); a 900 km run; 10⁹ minutes | Rejected: an entry cannot be longer than one day | Pass | `test_services.test_very_large_numbers_are_rejected` |
| LE-12b | E | Reps 10,000 vs 10,001; duration 1,440 vs 1,441 min | Upper limits accepted; one above refused: "Reps must not be more than 10,000." / "Duration (minutes) must not be more than 1,440." | Pass | Manual, and `test_validation.test_boundaries_are_inclusive` |
| LE-13 | E | Decimal comma "2,5" | Helpful message: use a dot for decimals | Pass | `test_validation.test_comma_decimal_gets_a_helpful_message` |
| LE-14 | I | Date tomorrow | "cannot be in the future" | Pass | `test_services.test_future_dates_are_rejected` |
| LE-15 | I | Date "2026-02-30" or "05/12/2026" | "must be a real date in the format YYYY-MM-DD" | Pass | `test_validation.test_impossible_or_badly_formatted_dates` |
| LE-16 | E | Date before 2000-01-01 | Rejected | Pass | `test_validation.test_very_old_dates_are_rejected` |
| LE-17 | N | Edit an entry and move it to another day | Moved; the old day disappears if now empty | Pass | `test_services.test_update_moves_entry_and_removes_the_empty_day` |
| LE-18 | N | Delete the only entry of a day | Entry and empty day removed | Pass | `test_services.test_delete_entry_removes_the_empty_day` |
| LE-19 | N | Log through the real form (GUI) | Row appears in table; totals update | Pass | `test_ui.test_log_exercise_and_meal_through_the_forms` |

### 3.3 Meals

| ID | Type | Input / steps | Expected result | Actual | How |
|---|---|---|---|---|---|
| ME-01 | N | Add, edit and delete a lunch with macros | All three succeed; totals follow | Pass | `test_services.test_log_update_delete` |
| ME-02 | E | Water, 0 kcal | Accepted (0 is valid) | Pass | `test_services.test_zero_calories_are_allowed` |
| ME-03 | I | Empty name, -10 kcal, missing kcal, type "brunch", protein -1 g | Each rejected with a clear message | Pass | `test_services.test_invalid_meals` |
| ME-04 | N | Filter by date range, type and text | Only matching meals | Pass | `test_services.test_filtering_meals` |
| ME-05 | N | Type a known meal name | Calories and macros filled from the latest such meal | Pass | `test_services.test_meal_templates_remember_latest_values` |
| ME-06 | D | Insert meal type "brunch" directly in SQL | CHECK constraint fails | Pass | `test_database.test_unknown_meal_type_is_rejected` |
| ME-07 | D | Insert negative calories directly in SQL | CHECK constraint fails | Pass | `test_database.test_negative_calories_are_rejected_by_the_database` |

### 3.4 Days, totals and body weight

| ID | Type | Input / steps | Expected result | Actual | How |
|---|---|---|---|---|---|
| DA-01 | N | Day with 2 meals and 2 workouts | Consumed, burned, net = consumed − burned, minutes | Pass | `test_services.test_daily_totals_and_net_calories` |
| DA-02 | E | Delete a day that has records | Confirmation lists the counts; cascade removes all entries | Pass | `test_services.test_delete_day_with_records_cascades` |
| DA-03 | E | Delete day: answer *No*, then *Yes* (GUI) | The question names the day and what it removes and says it cannot be undone; *No* keeps everything; *Yes* deletes | Pass | `test_ui.test_delete_day_needs_confirmation_naming_what_goes` |
| DA-04 | N | Run logged on 5 Dec, then a weight of 90 kg logged for 1 Dec; then the weight cleared | Entry recalculated with 90 kg (more kcal); clearing restores the original calories | Pass | `test_services.test_logging_weight_recalculates_later_entries` |
| DA-05 | I | Weight -70, 0, 5, 1,000 kg | Rejected (range 20-500 kg) | Pass | `test_services.test_invalid_body_weights` |
| DA-06 | N | Change default weight | Entries using the default are recalculated | Pass | `test_services.test_default_weight_change_recalculates` |
| DA-07 | N | Save day notes | Stored and shown in Calendar | Pass | `test_services.test_day_notes` |
| DA-08 | N | Workouts on the last 4 days | Streak = 4; a gap resets it; today not yet logged does not break it | Pass | `test_analytics.test_streak_*`, `test_services.test_streak` |

### 3.5 Search

| ID | Type | Input / steps | Expected result | Actual | How |
|---|---|---|---|---|---|
| SE-01 | N | "run" | Finds the exercise "Running" and the meal "Running snack bar" | Pass | `test_services.test_text_matches_exercises_and_meals` |
| SE-02 | N | Text that only appears in notes ("park") | The one matching entry | Pass | `test_services.test_text_matches_notes` |
| SE-03 | N | One-day range; kind = meals; exercise type = reps; meal type = dinner | Only the matching rows | Pass | `test_services.test_date_range`, `test_kind_and_type_filters` |
| SE-04 | S | `'; DROP TABLE meals; --` and `%` `_` | Treated as text; tables intact | Pass | `test_services.test_sql_injection_is_treated_as_plain_text` |
| SE-05 | I | From date after To date; 101-character text; unknown kind | Clear messages ("Search text must be at most 100 characters.") | Pass | `test_services.test_invalid_search_input` |

### 3.6 Goals

| ID | Type | Input / steps | Expected result | Actual | How |
|---|---|---|---|---|---|
| GO-01 | N | Daily burn 400 kcal, 450 burned | Achieved | Pass | `test_analytics.test_daily_burn_achieved_on_track_and_behind` |
| GO-02 | N | Daily burn 400 kcal when half the active day has passed: 250 burned / 100 burned | On track / Behind | Pass | same |
| GO-03 | N | Weekly 140 min, day 3 of 7 (60 min expected): 60 min / 30 min / 140 min | On track / Behind / Achieved | Pass | `test_analytics.test_weekly_minutes_uses_expected_progress` |
| GO-04 | N | Daily intake limit 2,000: 1,500 eaten / 2,300 eaten | On track / Behind ("300 kcal over") | Pass | `test_analytics.test_intake_limit` |
| GO-05 | N | Target 70 kg from 80 kg, 60-day deadline, day 30: 74 kg / 78 kg / after the deadline | On track / Behind / Behind | Pass | `test_analytics.test_weight_goal_with_deadline` |
| GO-06 | E | Weight goal with no weight logged | "No data": log your body weight | Pass | `test_analytics.test_weight_goal_without_data` |
| GO-07 | E | Progress above 100 % | Bar capped at 100 % | Pass | `test_analytics.test_progress_fraction_is_capped` |
| GO-08 | D | Second active "daily burn" goal | A note says in advance that saving replaces the current goal; old goal paused; DB index prevents two | Pass | `test_services.test_new_goal_replaces_the_active_goal_of_the_same_type`, `test_database.test_only_one_active_goal_per_type` |
| GO-09 | I | Target 0; 20,000 min/week; deadline in the past; unknown goal type | Rejected ("Target (min/week) must not be more than 10,080.") before any question is asked | Pass | `test_services.test_invalid_goals` |

### 3.7 Database and files

| ID | Type | Input / steps | Expected result | Actual | How |
|---|---|---|---|---|---|
| DB-01 | D | First start | All tables, indexes and 12 starter exercises created | Pass | `test_database.test_first_launch_creates_all_tables`, `test_services.test_new_database_gets_starter_exercises` |
| DB-02 | D | Second start | Data kept; schema not recreated | Pass | `test_database.test_second_launch_is_not_new_and_keeps_data` |
| DB-03 | D | Entry pointing to a missing day | FOREIGN KEY error | Pass | `test_database.test_foreign_keys_are_enforced` |
| DB-04 | D | Error in the middle of a two-statement transaction | Both statements rolled back | Pass | `test_database.test_failure_rolls_back_every_statement` |
| DB-05 | D | Transaction inside a transaction | Joins the outer one | Pass | `test_database.test_nested_transaction_joins_the_outer_one` |
| DB-06 | E | Open a text file as the database | Friendly "not a Health & Fitness Tracker database" message | Pass | `test_database.test_not_a_database_file_gives_a_friendly_error` |
| DB-07 | N | Back up the database | Copy contains the same data | Pass | `test_database.test_backup_copies_the_data` |
| DB-08 | D | Load sample data when logs exist | Refused; real data untouched | Pass | `test_reports.test_seed_never_mixes_with_existing_data` |
| DB-09 | N | Export report as TXT and CSV | Files written; CSV reads back correctly | Pass | `test_reports.test_export_text`, `test_export_csv_can_be_read_back` |
| DB-10 | E | Export to an impossible path | "Could not write…" message, no crash | Pass | `test_reports.test_export_to_an_impossible_path` |

### 3.8 Reports and charts

| ID | Type | Input / steps | Expected result | Actual | How |
|---|---|---|---|---|---|
| RC-01 | N | Weekly report | Monday-Sunday bounds; totals equal the sum of the days | Pass | `test_reports.test_bounds`, `test_totals_and_averages` |
| RC-02 | N | Monthly report | Whole month, leap years handled | Pass | `test_reports.test_monthly_report`, `test_analytics.test_month_bounds_including_leap_year` |
| RC-03 | E | Empty or future period | Zero totals / no days, no crash | Pass | `test_reports.test_empty_period`, `test_future_period_has_no_days` |
| RC-04 | N | All four charts with demo data | Built with titles, goal lines, hover targets | Pass | `test_charts.test_all_four_charts_with_data` |
| RC-05 | E | Charts for a range with no data | "No data" message instead of an empty plot | Pass | `test_charts.test_charts_with_no_data_show_a_message` |
| RC-06 | N | Show as table | Table has one row per day | Pass | `test_ui.test_chart_table_view_matches_the_data` |
| RC-07 | N | Save PNG | File written | Pass | `test_charts.test_save_png` |

### 3.9 Interface, preferences and design (version 1.1)

The **Report** column gives the matching case in Section 5.3 of the report.

| ID | Type | Input / steps | Expected result | Actual | How | Report |
|---|---|---|---|---|---|---|
| UX-01 | N | First start of an empty diary; choose *Skip* | Welcome screen appears once; the flag is stored; it never appears for a diary that already has records | Pass | `test_preferences.test_a_new_empty_diary_needs_onboarding`, `test_an_existing_diary_is_never_interrupted`, `test_ui.test_welcome_screen_choice_is_stored` | T19 |
| UX-02 | N | Save an exercise | Toast "Saved …" in the corner; no dialog | Pass | `test_ui.test_saving_shows_a_toast_instead_of_a_dialog` | T20 |
| UX-03 | N | Ctrl+N on the Dashboard, in Meals and in Goals | Dashboard and Meals open the Log Activity form; Goals starts a new goal in place | Pass | `test_ui.test_ctrl_n_starts_a_new_entry_from_any_section` | T21 |
| UX-04 | N | Switch to the dark theme, then reopen the app | Whole window recoloured; same section open; theme and last section restored | Pass | `test_ui.test_theme_switch_rebuilds_the_window_and_is_remembered`, `test_last_section_is_reopened` | T22 |
| UX-05 | E | Window at 1024 × 700 | Icon sidebar; every section's header and content fit | Pass | `test_ui.test_fits_the_minimum_window_size` | T23 |
| UX-06 | E | Every text and outline colour pair in both themes | Text ≥ 4.5:1, outlines and indicators ≥ 3:1 | Pass | `test_theme.test_text_meets_wcag_aa`, `test_outlines_and_indicators_meet_the_non_text_minimum` | T24 |
| UX-07 | N | Open every section | A heading, a purpose line and exactly one primary action | Pass | `test_ui.test_every_section_has_a_heading_a_purpose_and_one_primary_action` | T25 |
| UX-08 | E | Open sections of an empty diary | An empty state that explains the section and offers one action | Pass | `test_ui.test_empty_sections_explain_themselves_and_offer_one_action` | T25 |
| UX-09 | N | Log Running, close and reopen the app | Log Activity preselects Running | Pass | `test_ui.test_the_form_remembers_the_last_exercise`, `test_preferences.test_follows_the_latest_log` | |
| UX-10 | I | Store an unknown preference key, a 200-character value, or a corrupt theme value | Unknown keys and overlong values refused with a message; a corrupt theme falls back to light | Pass | `test_preferences.test_unknown_keys_are_refused`, `test_overlong_values_are_refused`, `test_a_corrupt_stored_value_falls_back_to_light` | |
| UX-11 | N | Help (F1) | A guide for every section and the shortcut list | Pass | `test_ui.test_help_has_a_guide_for_every_section_and_the_shortcut_list` | |
| UX-12 | N | Take the tour | Visits the sections and ends on Log Activity | Pass | `test_ui.test_guided_tour_visits_the_sections_and_ends_on_log_activity` | |
| UX-13 | N | The five usability tasks (log a run, find yesterday's meals, edit a record, set a weekly goal, export a report), driven through the real widgets | Each task completes along the shortest path in the report | Pass | `test_ui.UsabilityWalkthroughTests` (5 tests) | 5.5 |

## 4. Manual interface checklist

These checks drive the real window with the demo database (`python main.py --db data/demo.db --seed`). They were run on Windows 11 at 125 % display scaling. Rows marked **Pass** were confirmed by a scripted run of the application, which also captured the screenshots in `docs/screenshots/` (retaken for version 1.1), or by the automated test named in Section 3. Rows marked **[ ]** are for your own final run-through before the demo: tick them when they are done.

| # | Check | Result |
|---|---|---|
| 1 | All ten sections open from the sidebar with no error | Pass |
| 2 | Ctrl+1 … Ctrl+9, Ctrl+0, Ctrl+N, Ctrl+L, Ctrl+F, F1 and F5 switch, start an entry, open help or refresh | [ ] |
| 3 | Live estimate updates while typing and shows the body weight used | Pass |
| 4 | Adding an exercise and a meal updates the tables, totals, sidebar "Today" summary and status bar, and shows a toast | Pass |
| 5 | Invalid reps show a message under the field and a red outline; the input is kept; nothing is saved | Pass |
| 6 | A blank meal name shows "Meal name is required." under the field | Pass |
| 7 | A future date shows a message under the date field | Pass |
| 8 | Calendar shows markers on active days and the selected day's details in the side panel | Pass |
| 9 | Calendar: Page Up / Page Down change the month; the Today button returns to today | [ ] |
| 10 | Calendar: Delete day → *No* keeps the day, *Yes* removes it | Pass |
| 11 | Double-clicking a row opens the edit dialog; saving updates the table | Pass |
| 12 | Date picker opens from ▾; arrow keys move without closing; Enter chooses | Pass |
| 13 | Exercises: a new exercise appears in the picker; a duplicate name is refused | Pass |
| 14 | Exercises: deleting a used exercise is refused with the number of entries | Pass |
| 15 | Goals: choosing a type that already has a goal shows the "Saving replaces your current goal" note; a negative target is refused | Pass |
| 16 | Meals and Search: results update as you type; SQL-like text is harmless | Pass |
| 17 | Search: "Show day in Calendar" opens the right day | [ ] |
| 18 | Progress Charts: tooltip on bars and points; crosshair on the weight chart | Pass |
| 19 | Progress Charts: "Show as table" lists one row per day | Pass |
| 20 | Progress Charts: "Save as PNG" writes an image file | [ ] |
| 21 | Reports: monthly report and "‹ Previous" navigation to the previous month | Pass |
| 22 | Reports: "Next ›" is disabled for future periods; *Export as text* / *Export as CSV* files open in Notepad / Excel | [ ] |
| 23 | File → Back up database… creates a copy that opens with `--db` | [ ] |
| 24 | At the minimum size (1024 × 700) the sidebar shows icons only and no button or field is hidden | Pass |
| 25 | Text is sharp at 125 % scaling | Pass |
| 26 | Layout at 100 % and 150 % scaling | [ ] |
| 27 | On a fresh clone or ZIP download, `run.bat` creates `.venv`, installs the requirements and starts the app | [ ] |
| 28 | Dark theme (Settings → Appearance): every section and chart is recoloured and readable | Pass |
| 29 | Welcome screen on a new diary: *Show me around* starts the tour, which ends on Log Activity | Pass |
| 30 | A toast disappears by itself after about 3.5 seconds, or at once when clicked | [ ] |
| 31 | Help (F1): the *Guide*, *Keyboard shortcuts*, *How calories are worked out* and *About* tabs open | Pass |

## 5. Known limitations

- Calories are estimates. MET values are averages and do not account for fitness level, terrain or heart rate.
- The app is single-user. Two copies of the app writing to the same file at the same time are prevented by SQLite locking, and the second copy shows "The database is busy".
- There is no undo after a confirmed delete. Use *File → Back up database…* before large clean-ups.
- In the light theme the orange chart series has a contrast of 2.88:1 against the white chart background, below the 3:1 guideline for graphics. Each series also has a legend entry and a hover tooltip, and *Show as table* gives the same numbers as text.
- The peer usability test in Section 5.5 of the report has not been run yet; its results table holds placeholders.
