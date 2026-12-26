# Quality (`quality_control`)

Standalone clean-room Quality Control application for Complete on Odoo 20.0.
Provides Quality Overview team dashboards, Control Points with Welford AVG/STD
statistical process control, automatic stock transfer check generation and
validation gating, multi-step inspection wizards with failure quarantine, and
four-stage Quality Alerts.

## Capabilities

- **Control points and checks:** Control-point forms load the point's `sequence` as a hidden field (the visible layout is unchanged), while the control-points list keeps the drag-handle Sequence column and its ordering.
- **Multi-check wizard:** The wizard walks the checks in deterministic sequence order (control-point sequence, then creation order), opens on the given current check or the first one, and moves to the next in that order after a pass or fail; launching from a check starts on that check.
- **Per-transfer checks:** `_get_quality_checks_to_do` evaluates each transfer's own checks; a batch transfer collects its pickings' pending checks one transfer at a time, so a check of another transfer never runs against the current transfer's checkable products.
- **Check generation:** Confirming moves groups them by transfer and excludes scrap moves (scrap flag or a scrap/inventory location end); scrap moves never generate checks.
- **Quality worksheet report:** The `quality_control.report_quality_check` report reads the checks with the current user's rights, so a user without check access (a portal user) gets the standard access error; once read access exists, the checks and their related worksheet data are resolved with elevated access and the baseline content renders.

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile) under `docs/assets/quality_control/`. The Wave R1 S3 captures (10–12) come from the delivered Complete UI:

![Control Points List (Wave R1)](../../docs/assets/quality_control/10-quality-points-list.png)

![Control Points List, Mobile (Wave R1)](../../docs/assets/quality_control/10-quality-points-list.mobile.png)

![Control Point Form (Wave R1)](../../docs/assets/quality_control/11-quality-point-form.png)

![Quality Checks List (Wave R1)](../../docs/assets/quality_control/12-quality-checks-list.png)

![Quality Checks List, Mobile (Wave R1)](../../docs/assets/quality_control/12-quality-checks-list.mobile.png)

![Quality Overview](../../docs/assets/quality_control/01-quality-overview.png)

![Control Point Form](../../docs/assets/quality_control/02-control-point-form.png)

![Quality Checks List](../../docs/assets/quality_control/03-quality-checks-list.png)

![Quality Check Form](../../docs/assets/quality_control/04-quality-check-form.png)

![Quality Alerts Kanban (Dark)](../../docs/assets/quality_control/05-quality-alerts-kanban-dark.png)

![Quality Alerts Kanban (Mobile)](../../docs/assets/quality_control/05-quality-alerts-kanban.mobile.png)

![Quality Alerts Kanban](../../docs/assets/quality_control/05-quality-alerts-kanban.png)
