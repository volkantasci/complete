Planning
========

Open-source AGPL-3 Planning application for shift scheduling, role allocation, open shifts, Gantt timeline visualization, and overlap conflict detection.

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile) under `docs/assets/planning/`:

![Planning Gantt (Dark)](../../docs/assets/planning/01-planning-gantt-dark.png)

![Planning Gantt (Mobile)](../../docs/assets/planning/01-planning-gantt.mobile.png)

![Planning Gantt](../../docs/assets/planning/01-planning-gantt.png)

![Planning By Role](../../docs/assets/planning/02-planning-by-role.png)

![Planning List](../../docs/assets/planning/04-planning-list.png)

## Wave R1 batch 045 delta

- Duration-based calendars and days: duration-based work-interval helpers, Gantt duration day rows, Auto Plan day shares and overload handling, progress bar, print split and title helper, and public-employee/HR-elevated resource rows for planners without HR rights.
- Self-service and collaboration: self-assign archived/light-user guards, self-unassign company/past/deadline guard with onchange warning and write check, switch-request clearing, publish & send with missing-work-email wizard/list, calendar resource filters created once, URL date scoping, and Open Shifts Kanban quick-create/Undo/split notice.
- Public-employee Planning action uses elevated access; has_slots stays unchanged; publisher activity filter is internal telemetry only. Reference-only activity-view hidden company field and publisher telemetry are not user-visible Complete changes.
- The 045 reference states (duration Gantt, Open Shifts Kanban, publish wizard missing-email list, print split, calendar filters) were not recaptured in this delivery; existing baseline screenshots remain the visual reference. See `complete-specs/slices/045-wave-r1-planning-field-service-sales-rental/` for the reference states and capture limitations.
