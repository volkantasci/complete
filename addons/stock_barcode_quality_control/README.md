# Barcode Quality bridge module (`stock_barcode_quality_control`)

Auto-installed bridge (`auto_install: True`) linking **Barcode** (`stock_barcode`) with **Quality Control** (`quality_control`).

- **Dependencies:** `stock_barcode`, `quality_control`
- **License:** AGPL-3

## Capabilities

- Grants `stock_barcode.group_barcode_user` the required Odoo 20 access rules across quality points, checks, alerts, stages, teams, reasons, tags, test types, and inspection wizards (`quality.check.wizard` / `quality.check.on.demand`).
- Exposes `quality_check_todo` and move-line `check_state` across single transfers and batch transfers, highlights the prominent green uppercase **QUALITY CHECKS** CTA while downgrading **Validate** to secondary while checks remain pending, and synchronizes completed line state when modals close (normalizing window-action responses that omit explicit `views` pairs).
- Enforces tracked-line missing-lot validation guards before running quality checks or validating transfers from Barcode, restricts non-manager validation while allowing Quality Managers to bypass, and surfaces the red on-demand **Quality Check** action inside single-transfer Actions sheets (intentionally omitted on batch transfers).

## Screenshots

![Barcode receipt with pending quality checks showing secondary Validate and green QUALITY CHECKS CTA](../../docs/assets/stock_barcode_quality_control/14-barcode-quality-picking-pending.png)

![Barcode Measure Quality Check wizard modal over incoming perishable receipt](../../docs/assets/stock_barcode_quality_control/15-barcode-quality-picking-wizard.png)

![Barcode incoming receipt Actions sheet with on-demand Quality Check and no Print CMR](../../docs/assets/stock_barcode_quality_control/16-barcode-quality-picking-actions.png)

![Barcode receipt with expiration dates and pending quality checks on mobile touch viewport](../../docs/assets/stock_barcode_quality_control/23-barcode-expiry-quality-receipt.mobile.png)
