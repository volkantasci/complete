Project Planning
================

Connects Projects and Tasks to workforce Planning shifts and shift
templates, and adds project-aware scheduling to Complete's Planning app.

Key capabilities
----------------

- Shifts carry a Project and a Task: the project synchronizes from the
  task (or the applied shift template), the task is filtered to the
  selected project, and empty shifts adopt their task assignees' employee
  resources.
- A database check keeps every task-linked shift on its project, and a
  project's company cannot change while its shifts live in another one.
- Changing the project or task of a published shift flags it as modified
  since publication.
- Shift templates can be scoped to a project and task; templates of
  private projects stay hidden from users who are neither project
  managers nor explicit team members.
- Schedule -> By Project groups shifts by project with capacity context;
  the base Schedule -> By Resource menu is redirected to the project-aware
  action (both are restored on uninstall).
- Projects get a Planned hours stat button, tasks a Scheduled date stat
  button, and both project dashboards embed a Planning tab.
- Exported iCalendar files and printed schedules carry project and task
  context.

License
-------

AGPL-3.0-only. Copyright 2026 Complete contributors.