# Project Time Off (`project_holidays`)

Auto-installed bridge linking **Project** (`project`) and **Time Off** (`hr_holidays`): links
the Project app to the time off of the project team.

## Capabilities

- `project.project.time_off_count` and a `Time Off` smart button (`action_view_time_off`) on the
  project form. The count covers the approved and requested time off of the project manager and
  of every task assignee; the button opens the `hr.leave` list filtered to them.
- `project.task.time_off_count` and `time_off_warning` on the task form: a `Time Off` smart button
  and a warning banner when an assignee has time off during the task period (`now` up to the
  task deadline, or 30 days when the task has no deadline).

## Notes

- Team members are resolved from users (`res.users`) to employees (`hr.employee.user_id`);
  portal users are ignored.
- Time off considered is `hr.leave` in `confirm` (requested), `validate1` and `validate`
  (approved) states; refused and cancelled requests are ignored.
- Timesheet-linking behaviour for time off stays the CE `project_timesheet_holidays` module; this
  bridge only surfaces the time off on projects and tasks.

## License

`AGPL-3.0-only`
