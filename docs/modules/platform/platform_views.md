# Phase 1 — Platform Views & Interactive Spreadsheets

Four original AGPL-3.0-only platform modules extend Odoo 20 Community's web client with editable matrix grids, retention/churn cohort analysis, geospatial OpenStreetMap views, and an interactive `o-spreadsheet` workbook editor.

| Module | View / Action | Depends | Purpose |
| --- | --- | --- | --- |
| `complete_web_grid` | `<grid>` view | `web` | Editable time-bucketed matrix grid with row/column totals and inline adjustment |
| `complete_web_cohort` | `<cohort>` view | `web` | Retention and churn lifecycle matrix across day/week/month/year intervals |
| `complete_web_map` | `<map>` view | `web`, `base_geolocalize` | Geospatial partner pin projection, Haversine routing, and OpenStreetMap links |
| `complete_spreadsheet` | `complete_spreadsheet_editor` client action | `spreadsheet`, `spreadsheet_account`, `spreadsheet_dashboard`, `mail` | Interactive `o-spreadsheet` workbook management, templates, live Odoo data snapshots, and Dashboard publishing |

All four modules ship with English and Turkish (`i18n/tr.po`) translations, backend `TransactionCase` tests, and headless Chromium `HttpCase` UI tests.

## 1. `complete_web_grid` — Editable Matrix Grid View

### XML Architecture

Register a `<grid>` view on any Odoo model with a date column and numeric measure:

```xml
<grid string="Timesheet Grid" editable="1">
    <field name="employee_id" type="row"/>
    <field name="date" type="col">
        <range name="week" string="Week" span="week" step="day"/>
        <range name="month" string="Month" span="month" step="day"/>
        <range name="year" string="Year" span="year" step="month"/>
    </field>
    <field name="unit_amount" type="measure"/>
</grid>
```

Server-side `ir.ui.view` validation enforces the `<grid>` root tag, valid `type` (`row`, `col`, `measure`), and valid `<range>` `span`/`step` attributes.

### Backend RPC API (`models/grid_mixin.py`)

- `complete_grid_read(domain, row_fields, col_field, measure_field, anchor_date=None, span="week", step="day")`:
  Groups records by row keys and calendar buckets (`day` or `month` columns across `week`, `month`, or `year` spans), returning row totals, column totals, grand total, weekend/today markers, and period navigation bounds. Checks `read` access.
- `complete_grid_adjust(row_values, col_field, col_date, measure_field, target_value, domain=None)`:
  Adjusts a grid cell to `target_value` by updating an existing matching record or creating a new record when no record exists for the bucket. Checks `write`/`create` access.

### Frontend (`static/src/grid/`)

Owl 3 controller (`CompleteGridController`) registered in `registry.category("views")` under `"grid"`. Uses Odoo 20 `Layout` and `ControlPanel` slots (`control-panel-buttons`, `control-panel-additional-actions`, `control-panel-actions`, `control-panel-navigation-additional`) with period step controls, span switcher, search bar, and click-to-edit numeric cells.

## 2. `complete_web_cohort` — Retention & Churn Cohort View

### XML Architecture

Register a `<cohort>` view on any model with start and stop date/datetime fields:

```xml
<cohort string="Subscription Retention"
        date_start="create_date"
        date_stop="write_date"
        interval="month"
        mode="retention"
        timeline="forward"/>
```

Supported intervals: `day`, `week`, `month`, `year`. Supported modes: `retention` (active share) and `churn` (exact complement `100% - retention`). Supported timelines: `forward` (`0, +1, +2, ...`) and `backward` (`-N, ..., -1, 0`).

### Backend RPC API (`models/cohort_mixin.py`)

- `complete_cohort_read(domain, date_start, date_stop, measure="__count", interval="month", mode="retention", timeline="forward", periods=16)`:
  Computes cohort start buckets, per-offset active/churned counts or weighted numeric measures, weighted column averages, future-cell masking, and clickable drill-down record IDs. Checks `read` access.

### Frontend (`static/src/cohort/`)

Owl 3 controller (`CompleteCohortController`) registered under `"cohort"` with interval switcher, retention/churn toggle, measure selector, opacity-shaded percentage cells, weighted average footer, and cell click drill-down into a filtered list/form window action.

## 3. `complete_web_map` — Geospatial OpenStreetMap View

### XML Architecture

Register a `<map>` view on `res.partner` or any model referencing a partner:

```xml
<map string="Customer Locations"
     res_partner="partner_id"
     routing="1"
     panel_title="Locations"
     default_order="name asc"
     limit="80">
    <field name="phone"/>
    <field name="city"/>
</map>
```

### Backend RPC API (`models/map_mixin.py`)

- `complete_map_read(domain, partner_field=None, display_fields=None, order=None, limit=80, routing=False)`:
  Resolves partner WGS84 coordinates (`partner_latitude`, `partner_longitude` from Community `base_geolocalize`), separates located pins from unlocated records, computes bounding boxes, accumulates total great-circle route distance via the Haversine formula, and builds an external `openstreetmap.org/directions` link. Checks `read` access.

### Frontend (`static/src/map/`)

Owl 3 controller (`CompleteMapController`) registered under `"map"` with an offline-safe projected SVG canvas (rendering pins and dashed route polylines without external tile server dependencies in restricted networks), zoom/fit controls, routing toggle with total `km` badge, interactive pin popup with Open/OSM actions, and a sidebar listing located and unlocated records.

## 4. `complete_spreadsheet` — Interactive `o-spreadsheet` Editor

Built directly on Odoo 20 Community's LGPL-3 `spreadsheet`, `spreadsheet_account`, and `spreadsheet_dashboard` addons, providing full interactive workbook creation, editing, revision tracking, templates, and Dashboard publishing without Enterprise dependencies.

### Model (`complete.spreadsheet`)

- Inherits `mail.thread` and `mail.activity.mixin`.
- Stores workbook JSON (`spreadsheet_data`, `spreadsheet_binary_data`), revision counter (`revision_count`), tags (`complete.spreadsheet.tag`), templates (`is_template`), and optional target dashboard group (`dashboard_group_id`) & published dashboard link (`dashboard_id`).
- Key methods:
  - `action_open_editor()` — opens the lazy-loaded client action `complete_spreadsheet_editor`.
  - `get_editor_payload()` / `save_editor_snapshot(data, name=None)` — loads/persists live `o-spreadsheet` JSON and bumps `revision_count`.
  - `action_insert_odoo_snapshot(model_name, field_names, domain=None, limit=50)` — queries any accessible Odoo model and injects a formatted header + data sheet into the workbook.
  - `action_create_from_template()` — clones a template into an active workbook.
  - `action_publish_to_dashboard()` — creates or updates a `spreadsheet.dashboard` record so teams can view the workbook inside Odoo's native Dashboards app.

### Frontend (`static/src/assets/` & `static/src/bundle/`)

- Registers `complete_spreadsheet_editor` via Odoo 20's `addSpreadsheetActionLazyLoader` so the `spreadsheet.o_spreadsheet` bundle is only fetched when a user opens the editor.
- Renders Odoo 20's live `SpreadsheetComponent` backed by an `o-spreadsheet` `Model` instance, with inline title editing, dirty state indicator, one-click Save, and Publish to Dashboard actions.

## Verification

- `complete_web_grid`: 7 tests (XML schema validation, week/month/year aggregation, inline cell update & record creation, headless Chrome browser test).
- `complete_web_cohort`: 7 tests (XML schema validation, retention/churn complement math, weighted numeric measures, headless Chrome browser test).
- `complete_web_map`: 7 tests (XML schema validation, pin/unlocated partitioning, Istanbul–Ankara Haversine distance check, indirect `partner_field` lookup, headless Chrome browser test).
- `complete_spreadsheet`: 6 tests (workbook lifecycle, template cloning, live Odoo model snapshot insertion, `spreadsheet.dashboard` publishing, headless Chrome `o-spreadsheet` editor load/rename/save persistence test).

Back to the [roadmap](../../roadmap.md).
