# Sales Timesheet Enterprise (`sale_timesheet_enterprise`)

Clean-room AGPL-3.0-only Sales Timesheet Enterprise addon for Complete on Odoo 20 Community.

- **Dependencies:** `sale_timesheet`, `timesheet_grid`
- **Auto-Install:** Yes (`application: False`)
- **License:** AGPL-3

## Capabilities

- **Timesheet Invoicing Policy:** company setting (`sale.invoiced_timesheet`) that chooses between **All recorded timesheets** and **Validated timesheets only**; switching it recomputes delivered quantities, quantities to invoice, and invoice status on confirmed timesheet-billed sales order lines.
- **Billability Control:** editable **Billable** toggle on eligible timesheet entries (`is_billable`, `is_billable_select`, `has_available_so`), while validated and invoiced entries stay protected.
- **Billable Time Targets & Employee Targets:** monthly billable hour target per employee, a dedicated SQL-backed **Employee Targets** list for timesheet approvers without HR access, and approver domain/multi-company rules.
- **KPI & Leaderboard Header:** server endpoints (`get_kpi_data`, `get_timesheet_ranking_data`) and OWL header components showing hours worked, billable hours vs target, billing rate, podium badges, and a dialog with ranked employees and a rotating tip.
- **Leaderboard Tips:** `hr.timesheet.tip` model with seeded motivational messages, list/form views, and menu entries under **Timesheets -> Configuration -> Billable Time**.
- **Timesheet Analysis Measures:** `billing_target` and `billing_time_target` SQL columns added to `timesheets.analysis.report`.
- **Settings:** Invoicing Policy, Billable Time Targets, and Leaderboard toggles under Timesheets Settings, with dynamic menu visibility.

## Wave R1 batch 045 delta

- **R36 merge selection:** overrides the timesheet merge hook to exclude lines whose reinvoicing move is posted (draft or cancelled reinvoicing moves remain mergeable) and uses the no-eligible-lines warning.
- **R37 menu blacklist:** maps the configuration/assistant/UoM-day/HR-user/leaderboard menu rules onto Complete's menu XML-IDs.
- **R38 sticky header:** sticky KPI/leaderboard header styles; the EE-only ActiveWatch task-name hooks and timer inline billable toggle remain out of scope.

No new screenshots were added for this delta; baseline captures remain.

## Screenshots

![My Timesheets](../../docs/assets/sale_timesheet_enterprise/01-my-timesheets.png)
