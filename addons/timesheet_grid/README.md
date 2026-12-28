# Timesheets (`timesheet_grid`)

Clean-room AGPL-3.0-only Timesheets Grid application for Complete on Odoo 20 Community.

Delivers full visual and UX parity for **My Timesheets**, **All Timesheets**,
**To Validate** (**Last Period** and **All Timesheets**), the global navbar
**Timesheets Systray** live timer popover (`Shift+R` / `Alt+Shift+R`), manager
validation and last-validated-date locking, **Merge Timesheets**, Timesheets Settings
(Time Rounding, Timesheets Assistant, Employee & Approver Reminders), automated
reminder crons, and dark-theme / mobile responsiveness.

## Wave R1 batch 045 delta

- **R36 merge selection:** `account.analytic.line._get_timesheets_to_merge()` returns draft lines with a project set, and the Merge Timesheets action uses the hook, warning when fewer than two lines are eligible.
- **R37 menu blacklist:** the Timesheets configuration, assistant and billable-time menus evaluate visibility against the user's companies, time-encoding unit, assistant/approver/HR groups and leaderboard toggle.
- **R38 sticky KPI header:** the KPI/leaderboard header stays sticky at the top-left of the scrolling grid; the EE-only ActiveWatch task-name hooks are out of scope.

No new screenshots were added for this delta; baseline captures remain.

## Wave R1 batch 047 delta

- **R10 systray:** the lazy session flag stays true on a database with no employee yet and hidden when employees exist but the user has none; the idle greeting falls back to the user's own name; list rows carry full-text tooltips; the copy button uses zero horizontal padding; opening the systray no longer pauses or resumes the timer.
- **R11 prefill:** `account.analytic.line._get_timesheet_systray_pre_filled_form_fields()` lists the prefillable fields and `default_get` drops the task prefill from the `timesheet_systray_prefill` context when the record is missing or inaccessible; the systray discards a stale stored prefill.
- **R12 copy guard:** the row copy action runs inside the shared view-button callback wrapper with an in-progress guard that ignores a second copy and row clicks while it runs.
- **R13 menu blacklist:** menu identifiers resolve through the model-data identifier conversion helper (missing identifiers yield an empty entry) and the days-encoding check compares resolved unit identifiers.
- **R16 overtime:** employee section indications show for any defined allocation with a non-zero difference, including positive overtime on non-working days.
- **R17 inline form:** the save button receives the disabled class while saving and the description input carries the standard text-field class.

Partial for the 047 package: the new Timesheets Assistant client surfaces of R14/R15/R18 (frequency viewer, suggestion model and rows, fake-event plugin, grid tour) and the R16.2 project/task overtime props are not yet built in Complete; the menu blacklist conditions of 045 R37, merge hook of R36 and sticky header of R38 are unchanged.
## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile) under `docs/assets/timesheet_grid/`:

![My Timesheets Grid (Dark)](../../docs/assets/timesheet_grid/01-my-timesheets-grid-dark.png)

![My Timesheets Grid (Mobile)](../../docs/assets/timesheet_grid/01-my-timesheets-grid.mobile.png)

![My Timesheets Grid](../../docs/assets/timesheet_grid/01-my-timesheets-grid.png)

![All Timesheets Grid (Dark)](../../docs/assets/timesheet_grid/02-all-timesheets-grid-dark.png)

![All Timesheets Grid](../../docs/assets/timesheet_grid/02-all-timesheets-grid.png)

![Validate Timesheets](../../docs/assets/timesheet_grid/03-validate-timesheets.png)
