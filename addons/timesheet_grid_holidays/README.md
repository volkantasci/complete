# Timesheets and Timeoff (`timesheet_grid_holidays`)

Auto-installed bridge linking the **Timesheets** grid (`timesheet_grid`) and **Time Off**
(`hr_holidays`): the timesheet grid reflects approved time off and public holidays.

## Capabilities

- `account.analytic.line.grid_time_offs(start_date, end_date, employee_ids)` returns, per
  employee (`str(employee_id)`, or `me` for the current user with the
  `get_current_user_time_off` context), the days covered by approved time off, requested time
  off and company public holidays, with the leave type/holiday name.
- The timesheet grid model fetches that data for the employee section (or the current user's own
  grid) and the grid controller marks the zero-value cells of those days with `o_grid_time_off`
  (`o_grid_time_off_requested` hatched for pending requests, `o_grid_time_off_holiday` for public
  holidays) so a zero-hours day covered by time off is not read as a missing timesheet.
- The existing `grid_unavailability` behaviour (weekends and calendar unusual days) is kept;
  the minority hours algorithm is untouched.

## Notes

- Time off days are an overlay: hours already logged on a cell (including the CE
  `project_timesheet_holidays` time-off timesheet lines) keep their normal value and are not
  recoloured.
- Public holidays are read from company `resource.calendar.leaves`; when the holiday names a
  calendar, only employees on that calendar get the day.

## License

`AGPL-3.0-only`
