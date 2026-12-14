# Project Enterprise HR (`project_enterprise_hr`)

Clean-room HR bridge connecting task assignees and project managers to their employee resource calendars and employment contract periods on Complete Project Gantt timelines.

- **Dependencies:** `project_enterprise`, `hr`
- **Auto-Install:** Yes (`application: False`)
- **License:** AGPL-3

## Capabilities

- Resolves each assignee's and project manager's HR employee resource calendar so Gantt unavailability, working-hours computation, and smart scheduling respect actual employee working schedules.
- Exposes per-user `working_periods` on `project.task` and `project.project` `get_gantt_data` responses and shades days outside active employment contract bounds cleanly across both Light and Dark (`#262a36`) themes.

## Screenshots

![Task Gantt with HR Contract Shading (Light)](../../docs/assets/project_enterprise_hr/01-task-gantt-by-assignee.png)

![Task Gantt with HR Contract Shading (Dark Mode)](../../docs/assets/project_enterprise_hr/22-task-gantt-dark.png)
