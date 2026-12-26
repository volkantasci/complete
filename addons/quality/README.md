# Quality Base (`quality`)

Core clean-room quality management data layer for Complete on Odoo 20.0.
Defines `quality.alert.team`, `quality.point`, `quality.point.test_type`,
`quality.check`, `quality.alert`, `quality.alert.stage`, `quality.reason`,
`quality.tag`, and quality spreadsheet template/history models.

## Wave R1 deltas

- The control-point form carries the point's `sequence` as a hidden field (alongside the hidden active/company data), so the form loads the sequence without changing the visible layout or field order.
- The multi-check wizard opener (`quality.check.action_open_quality_check_wizard`) orders the checks in deterministic sequence order (control-point sequence, then creation order) and starts on the given current check or the first sorted check; the `quality.check.wizard` next/previous navigation follows the same order.
