=================
Time Off Timeline
=================

The bridge between the Time Off application and the Gantt view: the time off of
the employees on a timeline, one row per employee, one pill per request.

User documentation: ``docs/modules/time_off_gantt.md``. The employee rows come
from ``hr_gantt`` (``docs/modules/employee_gantt.md``).

Installation
============

The module installs by itself once Time Off, Import and the Employees timeline
bridge are installed. It is not an application and adds no menu, group,
access right, record rule or setting.

What the module adds
====================

- **Two Gantt views.** The leave view shows time off requests; the report view
  shows the Community's time-off report. The Overview menu opens the leave view
  for Officers and Administrators, and the report view for every other user with
  a Time Off group. Management > Time Off gets the leave view as its last view.
- **Pills.** An Officer reads the type's code and the duration; others read the
  duration. A request of one day or less reads its duration alone on the Month
  and Quarter ranges, whatever the search holds.
- **Rows.** A search on employees lists every matching employee of the user's
  current companies, also one without a leave, when the employee field is the last
  grouping level; this holds with several grouping levels (for example Department
  then Employee), the employee rows carrying their parent group values. A search on
  the requests lists only the employees who have matching requests; a condition on
  the report's department, which is copied from the request, disables the employee
  helper. A search on the report's job position or company is mapped to the current
  employee first.
- **Unavailable days.** Approved leaves grey their days, also for flexible
  schedules, by the request's unit (half day, hours, days). The attendance views
  take the same leaves into account and subtract them from the hours expected of
  fixed schedules.
- **The hours label.** For a fixed schedule the hours to work in the period,
  less leave; for a flexible schedule the hours of approved leave. Approved time off
  whose type counts as working time counts as worked time: it is the only worked
  time of a fully flexible employee (its hours shared over the calendar days inside
  the window), and for a scheduled employee only the hours exceeding the scheduled
  hours over the same window are added. So a 4-hour working-time leave on a
  non-working day of a 40-hour week reads 44 hours.
- **The employee card** with a leave band: the schedule button for everyone, the
  leave lines and the pencil for Employees officers.
- **Import and Export** in the gear of the leave view.

- **The leave popover.** A click or a tap on a pill opens a popover with the
  request's type, dates, number of days, allocation warning and description. Its
  buttons follow the state and what the Community allows: Edit, Save, Approve,
  Refuse, Discard and Delete. The report view's popover offers Delete alone.
  Expand opens the request's form; a double click opens its dialog.
- **Moves, resizes and copies** in the leave view, through the Community's own
  checks, with Undo. Second Approval and Approved pills are locked; a copy is
  refused except for a Refused or Cancelled request.
- **The split tool.** Officers and Administrators split a request at a day border
  with a click and join the parts again with Undo; each Approved part keeps its own
  leave.
- **The phone.** A tap opens the popover as the Gantt view's bottom sheet, with no
  split tool.
- **The New button and dialog.** The leave view's New button (plain text, primary,
  the ``c`` access key, no icon) opens the Community dashboard's New Time Off form
  in a medium dialog; its own cancel/save controls are kept, and cancelling a
  request reloads the Gantt. A user with no employee in the current company and no
  default employee in the context gets the UserError alert instead. The report
  view stays read-only and shows no New button.
- **Pill title.** The leave and report pill titles are kept on one line (nowrap) with
  one step of horizontal padding, and carry the full pill display name as tooltip so
  a truncated title can be read on hover. The deferred-request warning marker stays
  as in the baseline (its own Payroll marks remain deferred with Payroll).
- **Hourly full-day requests.** An hourly request created with the full, morning or
  afternoon duration resolves its start and end hours from the employee's schedule
  in the leave creation, so an employee with only the time-off employee group can
  create it; the schedule lookup uses the system's access and the written values
  keep the creator's rights.

Creating leaves from the cells, and the hourly multi-create across employees
(duration kept for an employee other than the dialog's one), follow in a later
release with the multi-create slice: until then a click, a double click or a drag on
an empty cell does nothing, and the New button's multi-selection behaviour waits for
the same slice.

For developers
==============

The client variants are ``hr_holidays_gantt_manager_hr_leave`` (leave view) and
``hr_holidays_report_gantt`` (report view). The renderer's ``hhgInputs`` getter
switches the pill inputs on and the cell inputs off for the next release. The popover
is built on the form ``hr_holidays_gantt.hr_leave_gantt_multi_create_view``. The
server side is in ``models/``: ``get_gantt_data``, ``_gantt_unavailability`` and
``_gantt_progress_bar`` are overridden on ``hr.leave``, and ``get_gantt_data`` on
``hr.leave.report.calendar``; ``create`` on ``hr.leave`` resolves the hours of an
hourly full/am/pm request; ``hhg_cut_request`` and ``hhg_rejoin_request`` split a
request and undo the split. The New button and its dialog live in
``static/src/time_off_controller.js``; the leave view names the dashboard's
new-time-off form view in ``form_view_id``.

Reads with system rights
========================

Two values are read with the rights of the system, because the user may lack a
right on the record behind them:

- the request unit of a flexible leave, in ``resource_calendar.py``: the
  schedule's intervals are computed for every employee in a batch, and the
  request behind a leave may not be readable by the user who looks at it;
- the hours per week of the schedule on the employee card, in
  ``hr_employee_public.py``: the card reads the public record of the employee,
  and the schedule button is for everyone, so the number comes from the
  employee's schedule, which the public record does not hold.

Nothing else is returned from them: a number, or a unit that decides an
interval.

Uninstall
=========

The uninstall hook gives the Overview menu the Community dashboard action, and
the dashboard and management actions their Community view modes.
