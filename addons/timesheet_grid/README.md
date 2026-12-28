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

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile) under `docs/assets/timesheet_grid/`:

![My Timesheets Grid (Dark)](../../docs/assets/timesheet_grid/01-my-timesheets-grid-dark.png)

![My Timesheets Grid (Mobile)](../../docs/assets/timesheet_grid/01-my-timesheets-grid.mobile.png)

![My Timesheets Grid](../../docs/assets/timesheet_grid/01-my-timesheets-grid.png)

![All Timesheets Grid (Dark)](../../docs/assets/timesheet_grid/02-all-timesheets-grid-dark.png)

![All Timesheets Grid](../../docs/assets/timesheet_grid/02-all-timesheets-grid.png)

![Validate Timesheets](../../docs/assets/timesheet_grid/03-validate-timesheets.png)
