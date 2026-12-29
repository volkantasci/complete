# Spreadsheet Edition (`spreadsheet_edition`)

Clean-room AGPL-3 collaborative spreadsheet editing framework built on Odoo 20
Community's `spreadsheet` (`o-spreadsheet`) engine, adding real-time collaborative
revisions, snapshots, Version History replay/fork/restore, cell comment threads,
Odoo Global Filters / Pivot / List / Chart authoring panels, view-level Insert in
Spreadsheet bridges, and restricted public collaborative editing.

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile) under `docs/assets/spreadsheet/`:

![Dashboards (Dark)](../../docs/assets/spreadsheet/01-dashboards-dark.png)

![Dashboards (Mobile)](../../docs/assets/spreadsheet/01-dashboards.mobile.png)

![Dashboards](../../docs/assets/spreadsheet/01-dashboards.png)

![Dashboard Invoicing](../../docs/assets/spreadsheet/02-dashboard-invoicing.png)

![Spreadsheet Editor](../../docs/assets/spreadsheet/03-spreadsheet-editor.png)

## Behaviour notes (R1 batch 043 deltas)

- **Archived records:** the spreadsheet data route (`/spreadsheet/data/<model>/<id>`) returns 404 for archived records on models with an active field (even with a valid shared access token).
- **Missing snapshot files:** reading a snapshot whose attachment file is missing from the filestore yields an empty JSON object (`{}`), so the editor opens an empty workbook instead of failing.
- **Pivot layout configurator:** dimension availability follows the shared pivot registry's groupable test (the Community 20261223 engine consumed by this module).
- Pivot formula autofill structure changes are Community-side engine behaviour; the shared engine is consumed as built by the 20261223 Community spreadsheet.
