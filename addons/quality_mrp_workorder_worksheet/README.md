# Quality Worksheets for Work Orders (`quality_mrp_workorder_worksheet`)

Auto-installed bridge (`auto_install: True`) linking **Quality Worksheets** (`quality_control_worksheet`) and **Quality steps for Manufacturing Work Orders** (`quality_mrp_workorder`).

- **Dependencies:** `quality_control_worksheet`, `quality_mrp_workorder`
- **License:** AGPL-3

## Capabilities

- Enables native property-based custom quality worksheet steps directly inside Shop Floor work-order cards without requiring Studio models.
- Auto-creates the backing check wizard modal, evaluates `worksheet_success_conditions` for both passing and failing property inputs, and advances `current_quality_check_id` upon completion.

## Screenshots

![Shop Floor native property-based quality worksheet step modal](../../docs/assets/quality_mrp_workorder_worksheet/13-shop-floor-worksheet-step-modal.png)
