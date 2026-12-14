# Project Planning (`project_forecast`)

Clean-room integration connecting Projects and Tasks to Complete Planning shifts, shift templates, capacity views, and project-scoped schedule analysis.

- **Dependencies:** `project`, `planning`
- **Auto-Install:** No (`application: False`, `uninstall_hook: _uninstall_hook`)
- **License:** AGPL-3

## Capabilities

- Adds **Project** and **Task** dimensions to Planning shifts (`planning.slot`), shift templates (`planning.slot.template`), search filters, and Planning Analysis SQL views with strict company consistency and non-private-task database constraints.
- Provides **Planning -> Schedule -> By Project** (hierarchical **Project > Resources** grouping), project-aware **Schedule -> By Resource**, **Planned** hours smart buttons on Projects, **Scheduled** date smart buttons on Tasks, embedded project Planning tabs, and project-scoped shift template access rules.
- Restores base Planning's Schedule by Resource menu action and permissive shift-template rule cleanly on uninstall.

## Screenshots

![Project Form with Planned and Timesheets Stat Buttons](../../docs/assets/project_forecast/10-project-form-forecast-stat.png)

![Planning Schedule by Project (Project > Resources)](../../docs/assets/project_forecast/11-planning-by-project-gantt.png)

![Planning Schedule by Resource with Project Progress](../../docs/assets/project_forecast/12-planning-by-resource-project-progress.png)

![Shift Template Form with Project and Task](../../docs/assets/project_forecast/14-planning-shift-template-project.png)

![Planning Schedule by Project Dark Mode](../../docs/assets/project_forecast/23-planning-by-project-gantt-dark.png)

![Planning Schedule by Project Mobile Calendar](../../docs/assets/project_forecast/27-planning-by-project-mobile.png)
