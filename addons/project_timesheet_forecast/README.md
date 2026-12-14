# Timesheet and Planning (`project_timesheet_forecast`)

Copyright 2026 Complete contributors — SPDX-License-Identifier: AGPL-3.0-only

Clean-room AGPL-3 bridge comparing planned workforce shifts against logged
timesheets. Auto-installs on top of Complete's `timesheet_grid` and
`project_forecast`.

## Features

- **Shift progress (R16):** every planning shift computes `effective_hours`
  (sum of matching `account.analytic.line` amounts) and `percentage_hours`
  against its allocation; timesheet create/write/unlink queue recomputation
  through `_recompute_planning_slots()` (W4).
- **Recorded stat button:** approvers open the filtered all-timesheets action
  straight from a shift form linked to a timesheet-enabled project.
- **Project stat override (R17):** projects carrying forecast shifts render
  `effective / planned <UoM>` with `stat_success_rate` and a `+N%` overrun
  sub-label once recorded time passes the forecast.
- **Planning & Timesheets Analysis (R18/A18/A26):** composable SQL view
  (`_select`/`_from`/`_where` UNION `_select_union`/`_from_union`/
  `_from_union_timesheet_uom`/`_where_union`) prorating dated human shifts
  across working days (attendance-backed, leave-excluded) beside timesheet
  lines normalized to hours; `formatted_read_group` defaults `entry_date*`
  ordering to DESC. Hidden from users lacking BOTH Planning Manager and
  Timesheet Approver via `_load_menus_blacklist()`.
- **Planning Analysis enrichment:** effective/remaining hours, progress % and
  hourly costs (group-gated) extend `planning.analysis.report` through the
  shipped `_select()`/`_join()` hooks.
- **Gantt integration:** `progress="percentage_hours"` fills and
  `progress_bar="resource_ids,project_id"` capacity bars, including the new
  project-allocation bar in `_gantt_progress_bar`.
- **My Timesheets carry-over (A25):** patches
  `CompleteTimesheetGridModel.prototype.fetchExtraData` to merge published
  shifts assigned to the current user as italic carry-over rows without
  duplicates.
- **Schedule → By Role:** redirects the base menu to the timesheet-aware
  role schedule action; `_uninstall_hook` restores
  `planning.planning_action_schedule_by_role` on removal (R20).

## Clean-room notes & assumptions

- Day buckets use the stored naive UTC wall-clock dates of shift boundaries;
  UoM normalization multiplies by `uom_uom.factor` assuming the standard
  Working Time category whose reference unit is the hour.
- Leave matching covers resource-bound and company-generic absences
  (`count_as` semantics are intentionally left to the calendar owner).
- The EE `task_with_hours` field widget has no Clean-room equivalent in the
  allowed sources, so the shift Task field keeps the shipped Project Planning
  presentation instead of inventing a proprietary widget.
- Timesheets Assistant event getters (model.md §8.2 extra) are deferred: no
  assistant framework exists inside the allowed read scope beyond
  `timesheet_grid`, whose assistant consumes analytic-line rules only.

## Security

- `ir.model.access`: project users read the analysis view; a global rule
  isolates rows to active companies plus unassigned-company records.
- Menu blacklist enforces the dual-group requirement dynamically.