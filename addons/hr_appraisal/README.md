Appraisals
==========

Clean-room AGPL-3 Employee Appraisals application for Odoo 20 Community.

Features
--------

- **Three-stage review lifecycle:** `Draft`, `Ongoing`, and `Done` with Kanban,
  List, Department-grouped Gantt, Calendar, Activity, Graph, and Pivot views.
- **Confidential split feedback:** Side-by-side Employee's Feedback and Manager's
  Feedback rich HTML panes with blurred pre-publication privacy overlays,
  publish toggles, forced-publication audit logging, expand-to-modal editing,
  and manager-only Final Rating and Private Note tabs.
- **Goals & hierarchical template library:** Five-step progress pills
  (`0%` to `100%`), color tags, multi-employee ownership, draggable org-chart
  Goal Template Hierarchy view, Open Library picker instantiating full nested
  goal trees, sibling completion pie-chart smart button, and recursive deletion.
- **Bulk campaigns & automated plans:** Launch Campaign wizard with live
  managerless/duplicate warnings, configurable company recurrence intervals,
  daily scheduled appraisal plan job, Employee profile smart buttons,
  Department Kanban pending counts, and departure cleanup.
- **Wave R1 (batch 044) delta:** appraisers are locked to Draft appraisals
  (server validation on non-draft appraiser writes, bypass context for the
  departure cleanup, read-only form field outside Draft); an explicitly listed
  appraiser outside the hierarchy manages the appraisal and the appraisee is
  never a manager of their own; non-officers create or move appraisals only
  for themselves or their reporting subtree and a self-created draft does not
  replace the employee's last-appraisal pointer; `Mark as Done` stamps the
  close date of appraisals closed now; duplicate warnings compare exact
  appraiser sets; archiving an ongoing appraisal frees the employee's
  next-appraisal date; the employee **Goals** smart button counts incomplete
  leaf goals; **Save as template** is gated to Appraisal Officers in the
  client menu; the **Send by email** composer posts the typed subject and
  body without re-rendering the template; declaration cleanup tolerates
  uninstalled sheet models (`hr_payroll` owns the declaration helpers).

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile) under `docs/assets/hr_appraisal/`:

![Appraisals Kanban (Dark)](../../docs/assets/hr_appraisal/01-appraisals-kanban-dark.png)

![Appraisals Kanban (Mobile)](../../docs/assets/hr_appraisal/01-appraisals-kanban.mobile.png)

![Appraisals Kanban](../../docs/assets/hr_appraisal/01-appraisals-kanban.png)

![Appraisal Form Split (Dark)](../../docs/assets/hr_appraisal/02-appraisal-form-split-dark.png)

![Appraisal Form Split (Mobile)](../../docs/assets/hr_appraisal/02-appraisal-form-split.mobile.png)

![Appraisal Form Split](../../docs/assets/hr_appraisal/02-appraisal-form-split.png)

![Goals Kanban](../../docs/assets/hr_appraisal/03-goals-kanban.png)

![Appraisals Reporting](../../docs/assets/hr_appraisal/04-appraisals-reporting.png)

![Appraisals List (mobile)](../../docs/assets/hr_appraisal/14-appraisals-list.mobile.png)

![Appraisals List](../../docs/assets/hr_appraisal/02-appraisals-list.png)

![Appraisal Form Ongoing](../../docs/assets/hr_appraisal/06-appraisal-form-ongoing.png)

![Appraisal Form Done](../../docs/assets/hr_appraisal/07-appraisal-form-done.png)

![Appraisal Private Note](../../docs/assets/hr_appraisal/05-appraisal-private-note.png)

![Appraisals List (dark)](../../docs/assets/hr_appraisal/08-appraisals-list-dark.png)
