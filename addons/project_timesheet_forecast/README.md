# Timesheet and Planning (`project_timesheet_forecast`)

Clean-room bridge comparing planned workforce shifts against logged timesheets across Gantt progress fills, project capacity bars, My Timesheets carry-over rows, and Planning & Timesheets Analysis reports.

- **Dependencies:** `timesheet_grid`, `project_forecast`
- **Auto-Install:** Yes (`application: False`, `uninstall_hook: _uninstall_hook`)
- **License:** AGPL-3

## Capabilities

- Computes shift `effective_hours` (across the shift window, assigned employees, and task + sub-task hierarchy) and `percentage_hours`, rendering live split-tone progress fills on Gantt pills, project capacity progress bars, a **Recorded** smart button on shift forms, and `effective / planned` progress with overrun indicators on Project Timesheets buttons.
- **Wave R1:** the shift **Recorded** action and the shift timesheet domain build their employee filter from the shift's public employees (`employee_public_ids`), so a planning manager without HR employee read rights gets the same timesheet domain and default employee (the first public employee, empty when the shift has none) with no access error.
- Injects published shifts as carry-over rows into **My Timesheets** grid, adds effective/remaining hours and hourly costs to Planning Analysis, and introduces **Planning -> Reporting -> Planning & Timesheets Analysis** (daily-prorated SQL view honoring employee working calendars and leaves, with Pivot and unstacked side-by-side Bar Graph views and multi-company / dual-group menu & ACL scoping).

## Screenshots

![Planning and Timesheets Analysis Pivot](../../docs/assets/project_timesheet_forecast/20-timesheet-forecast-pivot.png)

![Planning and Timesheets Analysis Unstacked Graph](../../docs/assets/project_timesheet_forecast/21-timesheet-forecast-graph.png)

![Planning and Timesheets Analysis Pivot Dark Mode](../../docs/assets/project_timesheet_forecast/24-timesheet-forecast-pivot-dark.png)
