# EE-2 holiday bridges — `planning_holidays`, `project_holidays`, `timesheet_grid_holidays`

Clean-room AGPL-3.0-only bridges that bring the three Enterprise time-off integrations to
Complete. Each module is `auto_install`, depends only on Complete/CE modules, and is built from
public Odoo 20 documentation, public third-party descriptions and public CE/Complete source — no
Enterprise code or private spec was read.

## Public sources

- Odoo 20 Community Book, Time Off — "Features That Need Odoo Enterprise":
  - `planning_holidays` — Planning Time Off: "The Planning app takes the time off into account
    when shifts are planned."
  - `project_holidays` — Project Time Off: "Links the Project app to the time off."
  - `timesheet_grid_holidays` — Timesheets and Timeoff: "Links the timesheets to the time off."
    (https://www.cybrosys.com/odoo/odoo-books/v20-community-edition/time-off/features-that-need-odoo-enterprise/)
- Third-party planning description of the time-off bridge behaviour (approved and requested time
  off on the schedule, shift warning "Name has time off during this shift: Leave type from start
  to end." with "(not yet approved)", `On Time Off` filter/column, hatched pending-request shade,
  note on approval) — https://smarterp.et/docs/en/planning/plan-around-time-off (read 2027-01-02).
- Odoo 20 documentation, Time Off / Working schedules: public holidays configured in Time Off
  appear in every app that uses working schedules (Planning, Project, Timesheets).
- Public Odoo 20 CE source: `hr_holidays` (`hr.leave` states confirm / validate1 / validate,
  `resource.calendar.leaves` created on validation, `holiday_id` link), `resource`
  (`resource.calendar.leaves`, `_leave_intervals_batch`), `planning`/Complete `addons/planning`
  (`planning.slot`, `get_gantt_data`, `_gantt_unavailability`, `_get_planning_leave_intervals`),
  `project` (`project.project`, `project.task`, `user_ids`, `date_deadline`),
  `project_timesheet_holidays` (CE time-off timesheet lines, untouched), Complete
  `addons/timesheet_grid` (`grid_unavailability`, `CompleteTimesheetGridModel`, `getCellMeta`).

## What already works in CE/Complete

- Approved time off becomes a `resource.calendar.leaves` entry of the employee's calendar; public
  holidays are calendar leaves without a resource. Planning already subtracts calendar leaves from
  the allocated time/available hours (`_gantt_unavailability`, `_get_planning_leave_intervals`) and
  hides the corresponding hours. `project_timesheet_holidays` (CE) creates timesheet lines on leave
  validation and public holidays. The timesheet grid already marks weekends and calendar unusual
  days as unavailable.

## 1. `planning_holidays` — Planning Time Off

Extends `planning.slot` and `hr.leave`.

- `on_time_off` (selection `approved` / `requested`, non-stored, searchable via
  `_search_on_time_off`): set when an assigned employee has a time off request overlapping the
  shift (`confirm` -> requested, `validate1`/`validate` -> approved) or a company public holiday
  overlaps it. The list view adds an `On Time Off` badge column (with warning/danger decoration),
  the search view an `On Time Off` filter (`[('on_time_off', '!=', False)]`), the gantt view adds
  the danger/warning decorations, and the kanban card a warning line.
- `time_off_warning` (computed char): `"<Name> has time off during this shift: <Leave type> from
  <start> to <end>."`, with `" (not yet approved)"` appended for pending requests. The shift form
  shows it as an alert banner; the list view has an optional column.
- `get_gantt_data` also returns `time_offs`: `{resource_id: [{start, stop, state, name, type}]}`
  for the displayed window (`approved`, `requested`, `holiday`). The Planning gantt model stores it
  and the renderer hatches the resource-row cells overlapping a pending request
  (`o_planning_time_off_requested`); approved time off and public holidays keep the calendar
  unavailability shading.
- On `hr.leave._validate_leave_request`, `planning.slot` gets a note on each overlapping shift
  ("<Name>'s <Leave type> was approved and overlaps this shift. Reassign it or turn it into an open
  shift.") **when the shift has a chatter** (`mail.thread` is provided by `planning_field_service`,
  not by `planning`); without it the overlap is still flagged by the computed fields.

Assumptions and limits:
- Pending requests never reduce allocated time (that stays the role of calendar leaves created on
  validation); the bridge only warns/hatches them.
- The gantt hatching is client-side; Python tests cover the server payload and the view/model
  wiring (list/search/form archs).

## 2. `project_holidays` — Project Time Off

Extends `project.project` and `project.task`.

- `project.project.time_off_count` and a `Time Off` smart button (`action_view_time_off`) on the
  project form. Team members = the project manager (`user_id`) plus every task assignee
  (`task_ids.user_ids`), resolved to employees through `hr.employee.user_id`. The count and the
  action domain cover `hr.leave` in `confirm`, `validate1` and `validate` states.
- `project.task.time_off_count` and `time_off_warning` plus a `Time Off` smart button and a
  warning banner on the task form when an assignee has time off during the task period (`now` up
  to `date_deadline`, or the next 30 days when the task has no deadline).

Assumptions and limits:
- Public description is one line ("Links the Project app to the time off"); the chosen surface
  is the project/task time off smart button + assignee warning, consistent with other
  project smart buttons and with how the other holiday bridges surface time off. No project-
  specific time-off timesheet or allocation rules were invented; CE `project_timesheet_holidays`
  keeps owning the timesheet linkage.
- Portal users are ignored; employees are looked up with `active_test=False`.

## 3. `timesheet_grid_holidays` — Timesheets and Timeoff

Extends `account.analytic.line` and the timesheet grid client.

- `account.analytic.line.grid_time_offs(start_date, end_date, employee_ids)` returns
  `{employee_id|'me': {date_iso: {state, name, type}}}` with `state` in `approved`, `requested`,
  `holiday` (company public holiday; a holiday with `calendar_id` applies only to employees on
  that calendar). `employee_ids=[]` with the `get_current_user_time_off` context resolves the
  current user's employee as `'me'`.
- The timesheet grid model fetches it for the employee section (section ids) or for the personal
  grid (`is_my_timesheets`), stores it in `extra.timeOffs`, and the controller's `getCellMeta`
  marks zero-value cells on those days with `o_grid_time_off` (`o_grid_time_off_requested`
  hatched for pending requests, `o_grid_time_off_holiday` for public holidays).
- `grid_unavailability` and the existing grid behaviour are untouched.

Assumptions and limits:
- Public description is one line ("Links the timesheets to the time off"); the chosen behaviour
  is a zero-hour-day overlay, not auto-filling hours. CE `project_timesheet_holidays` remains the
  author of the actual time-off timesheet lines; cells with logged hours keep their value and are
  not recoloured.
- The grid overlay is client-side; Python tests cover the payload and the
  `grid_unavailability` interaction.

## Verification

- Fresh DB `ee2_hol_p11` (`project,hr_timesheet,timesheet_grid,planning,project_holidays,
  timesheet_grid_holidays,planning_holidays`), `--test-tags /project_holidays,/timesheet_grid_holidays,/planning_holidays`:
  18 tests, 0 failed, 0 errors (see the implementer report for the raw counts).
- Planning-only fresh DB `ee2_hol_p10` (`hr_holidays,planning,planning_holidays`): 6 tests, 0 failed.

## Provenance & process

- Track: `original` (new bridge modules), clean-room from public documentation and public
  CE/Complete source only; Enterprise code and private specs were not read.
- Implementer session: `e5a2029d-f1f5-4201-8747-59114b6ae298`.
- Work order: `complete-coord/ee-parity-r1/work-orders/ee2-holiday-bridges.md`; WOA run
  `20270102-112826-c64f80` (supervisor-managed).
- Turkish `tr.po` translations: NOT DONE in this pass (deferred to the wave i18n pass).
