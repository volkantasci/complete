# Repair features for Quality Control (`quality_repair`)

Auto-installed bridge (`auto_install: True`) linking **Repair** (`repair`) and **Quality Control** (`quality_control`).

- **Dependencies:** `repair`, `quality_control`
- **License:** AGPL-3

## Capabilities

- Generates operation and product quality checks on Repair Order confirmation and direct confirmed creation, rejects unsupported `move_line` triggers on `repair_operation`, refreshes product-specific checks when the repaired product changes, keeps `lot_ids` synchronized with the repair lot, and clears pending checks on cancellation.
- Redirects `product_location_dest_id` to the configured failure location on failed checks and blocks standard users on `action_repair_done()` until checks are completed while allowing Quality Managers to bypass.
- Highlights **Quality Checks** alongside a downgraded **End Repair** action and adds **Quality Alerts** and **Quality Checks** smart buttons across desktop and responsive mobile layouts.

## Screenshots

![Repair Order form with Quality Checks header button and smart buttons (desktop light)](../../docs/assets/quality_repair/17-repair-order-quality-smart-buttons.png)

![Repair Order form responsive single-column layout (mobile 390x844)](../../docs/assets/quality_repair/25-repair-order-quality-smart-buttons.mobile.png)
