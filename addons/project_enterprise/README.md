# Project Enterprise (`project_enterprise`)

Clean-room Gantt timeline, OpenStreetMap task mapping, working-calendar scheduling, overlap/dependency conflict detection, Auto Plan smart scheduling, and landscape PDF schedule printing for Complete Project.

- **Dependencies:** `project`, `web_map`, `web_gantt`
- **Auto-Install:** Yes (`application: False`)
- **License:** AGPL-3

## Capabilities

- **Task & Project Timelines (Gantt):** Full Gantt views on tasks (grouped by Assignees or Project) and projects (grouped by Project Manager), with compact working-calendar capacity bars (`120h`, `48h 30m`, over-capacity red indicators), bottom **Total** capacity bar, unscheduled side panel, and interactive header milestone diamond markers & project span pins with `MilestonesPopover`.
- **Conflict Detection & Auto-Rescheduling:** Live overlap warnings across shared assignees exceeding workable calendar hours, dependency ordering warnings with **Check it out** conflict drill-down, Auto-Reschedule modes (**Manual**, **Use Buffer**, **Keep Buffer**), and topological **Auto Plan** smart scheduling with rollback undo.
- **OpenStreetMap Task Map & Task Calendar Print:** Split-pane OpenStreetMap view with clustered pins, collapsible **Unlocated** drawer, and clean 6-row task popups (zero proprietary routing-token upsell banners), plus landscape A4 QWeb-PDF **Print** from both Task Gantt and Task Calendar cog menus (automatically hidden on Day scale).

## Screenshots

![Task Gantt by Assignee](../../docs/assets/project_enterprise/01-task-gantt-by-assignee.png)

![Task Gantt by Project](../../docs/assets/project_enterprise/02-task-gantt-by-project.png)

![Task Gantt Popover with Overlap Warning](../../docs/assets/project_enterprise/03-task-gantt-popover.png)

![Task Gantt Auto-Reschedule Modes](../../docs/assets/project_enterprise/04-task-gantt-reschedule-methods.png)

![Task Gantt Unscheduled Side Panel](../../docs/assets/project_enterprise/05-task-gantt-side-panel.png)

![Project Gantt with Popover](../../docs/assets/project_enterprise/06-project-gantt.png)

![Task Map View (OpenStreetMap)](../../docs/assets/project_enterprise/07-task-map-view.png)

![Task Form with Overlap and Dependency Warnings](../../docs/assets/project_enterprise/08-task-form-planning-warnings.png)

![Task Calendar View with CogMenu Print](../../docs/assets/project_enterprise/09-task-calendar-view.png)

![Task Gantt Dark Mode](../../docs/assets/project_enterprise/22-task-gantt-dark.png)

![Task Form Mobile Touch](../../docs/assets/project_enterprise/26-task-form-mobile.png)
