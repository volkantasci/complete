# Phase 1 — Platform Views & Interactive Spreadsheets

Original AGPL-3.0-only platform modules extend Odoo 20 Community's web client with editable matrix grids, retention/churn cohort analysis, geospatial OpenStreetMap views, and collaborative `o-spreadsheet` editing. The earlier `complete_web_grid`, `complete_web_cohort`, `complete_web_map` compatibility bridges and the `complete_spreadsheet` editor were retired in Wave 023b / D1 and replaced by the modules below.

| Module | View / Action | Depends | Purpose |
| --- | --- | --- | --- |
| `web_grid` | `<grid>` view | `web` | Full-featured editable time-bucketed matrix grid (`ir.ui.view` `type='grid'`, Day/Week/Month/Year ranges, sections, unavailability shading, frosted sticky rails, inline edit & drilldown, proportional barchart, dark mode) |
| `web_cohort` | `<cohort>` view | `web` | Full-featured retention/churn cohort matrix (`ir.ui.view` `type='cohort'`, 16-column forward/backward timelines, Measures/Interval/Download toolbar, teal-opacity heatmap cells, weighted averages, `.xlsx` export, dark mode) |
| `web_map` | `<map>` view | `web_enterprise`, `base_geolocalize` | Interactive slippy-tile OpenStreetMap / optional Mapbox view (`ir.ui.view` `type='map'`, resizable split pane, grouped colored pins, stacking & offsets, popover cards, routing, Google Maps export, mobile Locations sheet, dark mode) |
| `spreadsheet_edition` | Fullscreen collaborative Spreadsheet Editor + View insertions | `spreadsheet`, `mail`, `web_enterprise` | Collaborative revision engine, real-time bus sync, periodic snapshots, Global Filters / Pivot / List / Chart / Comments / Version History panels, and Pivot/Graph/List/Kanban **Insert in Spreadsheet** bridges |
| `spreadsheet_dashboard_edition` | `action_edit_dashboard` + Dashboards authoring | `spreadsheet_dashboard`, `spreadsheet_edition` | Live Dashboards spreadsheet editing, **Published** toggle switch, **New** & **Edit in Spreadsheet** configuration actions, debug-mode sidebar edit button, **Dashboards** insertion tab + **Blank dashboard** modal |
| `spreadsheet_edition_account` | Fiscal-year metadata bridge | `spreadsheet_edition`, `spreadsheet_account` | Injects active company fiscal-year start/end dates into Spreadsheet Editor config for accounting date filters |

All platform view modules ship with backend `TransactionCase` tests and headless Chromium `HttpCase` UI tests.

## 1. `web_grid` — Editable Matrix Grid View

### XML Architecture

Register a `<grid>` view on any Odoo model with a date column and numeric measure:

```xml
<grid string="Timesheet Grid" editable="1" barchart_total="1" create_inline="1" display_empty="1">
    <field name="employee_id" type="row" section="1"/>
    <field name="project_id" type="row"/>
    <field name="date" type="col">
        <range name="day" string="Day" span="day" step="day" hotkey="e"/>
        <range name="week" string="Week" span="week" step="day" default="1" hotkey="w"/>
        <range name="month" string="Month" span="month" step="day" hotkey="m"/>
    </field>
    <field name="unit_amount" type="measure" widget="float_time"/>
    <field name="validated" type="readonly" operator="bool_and"/>
</grid>
```

Server-side `ir.ui.view` validation (`_validate_tag_grid`) enforces the `<grid>` root tag, valid `type` (`row`, `col`, `measure`, `readonly`), and valid `<range>` `span`/`step` attributes. `web_grid` is `auto_install: True` on `web`, registers `ir.ui.view` `type='grid'` and `ir.actions.act_window.view` `view_mode='grid'`, and exposes `grid_update_cell`, `grid_unavailability`, and `web_grid_read_matrix` on `models.Base`.

### Frontend (`web_grid/static/src/`)

Owl 3 controller (`GridController`), renderer (`GridRenderer`), model (`GridModel`), arch parser (`GridArchParser`), and `grid_components` registry registered in `registry.category("views")` under `"grid"`. Renders CSS Grid matrix columns with `4px` column gutters, frosted-glass sticky row-label and total rails, weekend & unavailability shading, full-row teal hover wash, cyan Today highlight, keyboard navigation (`Enter`, `Tab`, `Shift+Tab`, `Escape`), `+ Add a line` inline triggers, proportional plum column bar chart with hover/mobile overtime pills, responsive mobile Day auto-switch, and dark-mode styling (`grid.dark.scss`).

## 2. `web_cohort` — Retention & Churn Cohort View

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

Supported intervals: `day`, `week`, `month`, `quarter`, `year`. Supported modes: `retention` (active share) and `churn` (exact complement `100% - retention`). Supported timelines: `forward` (`0, +1, ..., +15`) and `backward` (`-15, ..., -1, 0`). Server-side `ir.ui.view` validation (`_validate_tag_cohort`) enforces required `date_start`/`date_stop` and allowed attributes.

### Backend RPC & Export (`web_cohort`)

- `models.Base.get_cohort_data(date_start, date_stop, measure, interval, domain, mode, timeline)`:
  Computes 16-column cohort start buckets, per-offset active/churned values, weighted column averages, future-cell masking, and formatted period ranges for tooltips.
- `POST /web/cohort/export`: Generates a styled `.xlsx` workbook (`Cohort <title> (<model>).xlsx`).
### Frontend (`web_cohort/static/src/`)

Owl 3 controller (`CohortController`), renderer (`CohortRenderer`), model (`CohortModel`), arch parser (`CohortArchParser`), and sample-data mock registered lazily in `web.assets_backend_lazy` under `"cohort"`. Includes **Measures**, **Interval** (persisted in `localStorage` under `scaleOf-viewId-<id>`), and **Download** controls, two-row grey header, rounded teal-opacity heatmap cells (`rgba(0, 160, 157, p)`), accurate retention/churn hover tooltips, row hover accent bar, bold **Average** footer, row click & middle/Ctrl-click drilldown, and dark-mode styling (`cohort.dark.scss`).

## 3. `web_map` — Geospatial OpenStreetMap View

### XML Architecture

Register a `<map>` view on `res.partner` or any model referencing a partner:

```xml
<map string="Customer Locations"
     res_partner="partner_id"
     routing="optimized"
     panel_title="Locations"
     default_order="name asc"
     limit="80">
    <field name="phone"/>
    <field name="city"/>
</map>
```

Server-side `ir.ui.view` validation (`_validate_tag_map`) enforces valid `routing` (`optimized` / `ordered`), at most one `<popover>` child, and allowed attributes. `res.partner` provides stored `contact_address_complete` and internal-user `update_latitude_longitude`; General Settings exposes an optional **Mapbox** token (`web_enterprise.token_map_box`) with live validation.

### Frontend (`web_map/static/src/`)

Owl 3 controller (`MapController`), renderer (`MapRenderer`), model (`MapModel`), arch parser (`MapArchParser`), geolocation/routing helper (`geolocation.js`), and AGPL-3 Web Mercator slippy-tile engine (`map_canvas.js`) registered lazily in `web.assets_backend_lazy` under `"map"`. Features a split view with `10px` draggable resize seam, collapsible `280px` Pin List sidebar with address autocomplete & user crosshair, 10-color grouped pins with stacking/micro-offsets, elevated Pin Popover cards (**Edit**/**View** + **Navigate to**), collapsible **Unlocated** records opening modal form dialogs, optional routing polylines and route metrics, Google Maps URL export, mobile **Locations** bottom sheet, and dark-mode styling (`map.dark.scss`).

## 4. Spreadsheet Edition — Collaborative `o-spreadsheet` Platform

Built on Odoo 20 Community's LGPL-3 `spreadsheet`, `spreadsheet_account`, and `spreadsheet_dashboard` addons, the `spreadsheet_edition*` modules provide collaborative editing, Dashboards authoring and fiscal-year metadata without Enterprise dependencies. See the [spreadsheet_edition README](../../../addons/spreadsheet_edition/README.md) for the full behaviour notes and screenshots.

## Verification

- `web_grid`: XML schema validation, matrix/unavailability/inline update RPCs, and headless Chrome browser tests.
- `web_cohort`: XML schema validation, retention/churn/backward/weighted `get_cohort_data`, `/web/cohort/export` `.xlsx` endpoint, and headless Chrome browser tests.
- `web_map`: XML schema validation, `_get_default_map_view`, `contact_address_complete`, internal-user `update_latitude_longitude`, `map_box_token` settings validation, and headless Chrome browser tests.
- `spreadsheet_edition`, `spreadsheet_dashboard_edition`, `spreadsheet_edition_account`: collaborative revision/snapshot/bus behaviour, dashboard editing, view-level Insert in Spreadsheet bridges, and backend/Chrome tests.

Back to the [roadmap](../../roadmap.md).
