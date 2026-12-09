# Worksheet for Quality Control (`quality_control_worksheet`)

Extends Quality Control Points, Quality Checks, the Receipt Quality Check validation modal, and Quality Check reports with property-based worksheet templates from `worksheet`.

## Features
- Seeds the `Worksheet` quality check test type (`quality_control_worksheet.test_type_worksheet`).
- Adds template selection and `Success Conditions` (using `quality_domain_field`) on `quality.point`.
- Inherits the configured worksheet template automatically on `quality.check` and auto-passes or auto-fails on **Validate** based on the success condition domain.
- Integrates multi-step modal validation (**Validate**, **Previous**, **Next**, **Discard**) via the `worksheet_validation` form controller.
- Appends the shared formatted worksheet summary to `quality_control.report_quality_check_document`.
