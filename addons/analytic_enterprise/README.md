# Analytic Accounting Enterprise (`analytic_enterprise`)

Auto-installed clean-room read-only fiscal-year Grid view extension for Analytic Reporting in Complete Accounting.

- **Dependencies:** `web_grid`, `analytic`, `account`
- **Auto-Install:** Yes (`application: False`)
- **License:** AGPL-3

## Capabilities

- Adds a read-only **Grid** view (`analytic_line_grid`) to both **Analytic Reporting** (`account.action_analytic_reporting`) and **Analytic Items** (`analytic.account_analytic_line_action_entries`) while preserving each action's default view mode.
- Exposes `account.analytic.line.grid_compute_year_range(anchor)` and registers `CompleteAnalyticGridController` / `CompleteAnalyticGridModel` in `web.assets_backend_lazy` so the **Year** range renders monthly columns spanning the company's exact fiscal year (including non-calendar fiscal years) and promotes leading row groupings into collapsible sections.

## Screenshots

![Analytic Reporting Grid View in Fiscal Year mode](../../docs/assets/analytic_enterprise/22-analytic-grid-year.png)

![Analytic Reporting Grid View in Month mode](../../docs/assets/analytic_enterprise/23-analytic-grid-month.png)

![Analytic Reporting Grid View in Dark Mode](../../docs/assets/analytic_enterprise/26-dark-analytic-grid.png)
