# Worksheet for Quality Control (`quality_control_worksheet`)

Clean-room Odoo 20.0 AGPL-3 module extending Quality Control Points, Quality Checks, the Receipt Quality Check validation modal, and Quality Check reports with property-based worksheet templates from `worksheet`.

## Features

- Seeds the `Worksheet` quality check test type (`quality_control_worksheet.test_type_worksheet`).
- Adds template selection and `Success Conditions` (using `quality_domain_field`) on `quality.point`.
- Inherits the configured worksheet template automatically on `quality.check` and auto-passes or auto-fails on **Validate** based on the success condition domain.
- Integrates multi-step modal validation (**Validate**, **Previous**, **Next**, **Discard**) via the `worksheet_validation` form controller.
- Appends the shared formatted worksheet summary to `quality_control.report_quality_check_document`.
- **Wave R1:** the multi-check wizard opens its checks in deterministic sequence order (control-point sequence, then creation order) — the extension's `action_open_quality_check_wizard` override uses the sorted check order and the given current check, and the step navigation keeps the worksheet-opening branch for worksheet-type checks.

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile touch) under `docs/assets/quality_control_worksheet/`:

- **Quality Control Point & Quality Check Worksheet**

  ![Quality Point Worksheet Form](../../docs/assets/quality_control_worksheet/quality-point-worksheet-form.png)

  ![Quality Check Worksheet Form (Light)](../../docs/assets/quality_control_worksheet/quality-check-worksheet-form.png)

  ![Quality Check Worksheet Form (Dark)](../../docs/assets/quality_control_worksheet/quality-check-worksheet-form-dark.png)

  ![Quality Check Worksheet Form (Mobile)](../../docs/assets/quality_control_worksheet/quality-check-worksheet-form.mobile.png)

- **Validation Wizard & Report**

  ![Quality Check Worksheet Wizard](../../docs/assets/quality_control_worksheet/quality-check-worksheet-wizard.png)

  ![Quality Worksheet Report (HTML)](../../docs/assets/quality_control_worksheet/quality-worksheet-report-html.png)

## License

`AGPL-3.0-only`
