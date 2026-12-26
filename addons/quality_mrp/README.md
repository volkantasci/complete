# Quality features for Manufacturing (`quality_mrp`)

Auto-installed bridge (`auto_install: True`) linking **Quality Control** (`quality_control`) and **Manufacturing** (`mrp`).

- **Dependencies:** `quality_control`, `mrp`
- **License:** AGPL-3

## Capabilities

- Generates manufacturing-level quality checks for Manufacturing Orders and backorders, validates operation picking types and related products, rejects unsupported `move_line` triggers on `mrp_operation`, redirects failed moves to configured failure locations (unpicking serials on `do_fail()`), and removes pending checks on cancellation.
- **Wave R1:** manufacturing move grouping groups moves by production order — both finished-product moves (`production_id`) and component moves (`raw_material_production_id`) — while excluding scrap moves (scrap flag or a scrap/inventory location on either end). Scrap moves never generate quality checks; product-level and component-level checks are created for the order, and a manual check may inspect either an output or a component of its production order.
- Highlights the primary **Quality Checks** header action while downgrading **Produce** to secondary when checks remain pending, exposes the `Quality Checks` modal wizard plus `Quality Alerts` and `Quality Checks` smart buttons, and enforces completion gating in `button_mark_done()` with Quality Manager bypass.
- Extends Manufacturing Quality Check QWeb worksheet reports to label MO origins (`Manufacturing Order`) and scope serial/lot choices to the inspected product.

## Screenshots

![Manufacturing Order form with highlighted Quality Checks CTA and smart buttons (desktop light)](../../docs/assets/quality_mrp/08-mo-form-quality-smart-buttons.png)

![Manufacturing Order Quality Check wizard modal (desktop light)](../../docs/assets/quality_mrp/09-mo-quality-check-wizard.png)

![Manufacturing Order form with expanded mobile stat-buttons sheet (mobile 390x844)](../../docs/assets/quality_mrp/24-mo-form-quality-smart-buttons.mobile.png)
