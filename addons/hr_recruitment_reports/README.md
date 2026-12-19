# Recruitment Reports (`hr_recruitment_reports`)

Recruitment reporting layer for applicants, stages and referral attribution.
Depends on `hr_recruitment`, `website_hr_recruitment`, `web_cohort` and
`link_tracker`, and installs itself automatically (`auto_install`) when those
modules are present.

## Provides

- Application Analysis (`hr.recruitment.report`): list, pivot, graph and
  cohort views of applicants, hires, refusals and in-progress counts by job,
  department, source, medium, team and recruiter, with date and
  recruiter filters.
- Hiring Velocity (`hr.recruitment.stage.report`): stage duration report with
  graph, pivot, cohort and list views for time-to-stage analysis.
- A reusable composer `_query()` API so other modules (including
  `hr_referral`) can add their own fields and measures without replacing the
  report models.
- OWL ranking and report widgets, plus report URLs wired into the HR
  Recruitment Reporting menus.

## Dependencies

`hr_recruitment`, `website_hr_recruitment`, `web_cohort`, `link_tracker`.

## Screenshots

- [Application Analysis](../../docs/assets/hr_recruitment_reports/application_analysis.png)
- [Hiring Velocity](../../docs/assets/hr_recruitment_reports/hiring_velocity.png)

## Provenance

Clean-room implementation for slice 036-wave-d8-hr-referral-reports from the
slice specification (`complete-specs/slices/036-wave-d8-hr-referral-reports`).
