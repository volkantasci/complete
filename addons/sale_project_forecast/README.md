# Sale Project Forecast (`sale_project_forecast`)

Clean-room bridge synchronizing Sales Order Items with Projects and Tasks on generated Planning shifts, service product policies, and resource auto-planning.

- **Dependencies:** `sale_project`, `sale_planning`, `project_forecast`
- **Auto-Install:** Yes (`application: False`)
- **License:** AGPL-3

## Capabilities

- Automatically propagates a confirmed Sales Order Line's linked Project and Task onto generated shifts and synchronizes Project, Task, and Sales Order Item selections bidirectionally on shift forms.
- Clears and disables **Plan Services** for manually delivered or milestone-billed service products, prioritizes single task assignees during order auto-planning, and aligns Gantt group-expansion contexts across all Schedule actions.

## Screenshots

![Planning Shift Form with Project, Task, Sales Order and Recorded Smart Buttons](../../docs/assets/sale_project_forecast/13-planning-shift-form-project-sale.png)
