# Planning Time Off (`planning_holidays`)

Auto-installed bridge linking **Planning** (`planning`) and **Time Off** (`hr_holidays`).
The Planning app takes employee time off and public holidays into account when shifts are
planned, and warns planners when a shift overlaps them.

## Capabilities

- `planning.slot.on_time_off` (`On Time Off`): approved or requested time off, or a company
  public holiday, overlapping the shift. It is stored and searchable, so the shifts list shows
  an `On Time Off` badge column and the search view has an `On Time Off` filter.
- `planning.slot.time_off_warning`: a sentence per assigned employee on time off during the
  shift, e.g. `Name has time off during this shift: Leave type from start to end.` with
  `(not yet approved)` appended for pending requests. The shift form shows it as a warning
  banner, the kanban card as a warning line, and the gantt pills get the warning decoration.
- `planning.slot.get_gantt_data` also returns `time_offs`: per-resource approved, requested and
  public-holiday intervals for the displayed window. The Planning gantt shades the requested
  (not yet approved) time off with a hatched overlay; approved time off and public holidays keep
  the calendar's unavailability shading.
- Approving a time off request posts a note on each overlapping shift when the shift has a
  chatter (`planning_field_service` adds `mail.thread`); otherwise the overlap is still flagged
  by the computed fields above.

## Notes

- Approved time off and public holidays are read from the employee's resource calendar leaves
  (already subtracted from Planning's allocated time and available hours by CE/Complete) plus
  the `hr.leave` requests of the shift's employees.
- Pending requests do not reduce allocated time; they only raise the warning and the hatched
  overlay.
- The gantt hatching is client-side (`static/src/planning_holidays_gantt.js`); the server
  payload is covered by Python tests and the view/model wiring is covered by list/search/form
  arch assertions.

## License

`AGPL-3.0-only`
