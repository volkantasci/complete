# Enterprise Maintenance (`maintenance_enterprise`)

Auto-installed bridge (`auto_install: True`) linking **Maintenance** (`maintenance`) and **Gantt View** (`web_gantt`).

- **Dependencies:** `web_gantt`, `maintenance`
- **License:** AGPL-3

## Capabilities

- Adds the month-scale Equipment Planning Gantt view to Maintenance requests with default **Open** and **Equipment** filters, colored request pills, current-day highlight, and a summary **Total** row.
- Allows horizontal date-only drag rescheduling (`gantt_reschedule=True`) while blocking cross-row reassignment between different pieces of equipment with a validation error.

## Screenshots

![Equipment Planning Gantt timeline in Maintenance (desktop light)](../../docs/assets/maintenance_enterprise/01-maintenance-planning-equipment-gantt.png)
