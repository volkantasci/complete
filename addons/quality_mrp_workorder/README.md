# Quality steps for Manufacturing Work Orders (`quality_mrp_workorder`)

Auto-installed bridge (`auto_install: True`) linking **Quality features for Manufacturing** (`quality_mrp`), **Manufacturing Shop Floor** (`mrp_workorder`), and **Barcodes** (`barcodes`).

- **Dependencies:** `quality_mrp`, `mrp_workorder`, `barcodes`
- **License:** AGPL-3

## Capabilities

- Implies `quality.group_quality_user` from `mrp.group_mrp_user`, forbids `on_demand` routing steps, and keeps MO checks, team open-check counts, archived-BoM product control points, and default **Quality Points** vs. **Manufacturing Steps** search filters cleanly isolated from work-order inspection steps.
- Integrates Pass-Fail, Instructions, and Measure inspection controls directly inside Shop Floor work-order cards (with formatted `<value> <unit>` persistence, compact Measure dialog, failure wizard launch, step advancement, and light/dark/mobile layouts), plus barcode command hooks.
- Exposes **Create a Quality Alert** and **Request Maintenance** action tiles inside the Shop Floor work-order **Options** popup and displays Work Order Operation links on the Quality Check form and QWeb PDF report (`Work Order` origin).

## Screenshots

![Shop Floor work-order Options popup with Quality Alert and Request Maintenance tiles](../../docs/assets/quality_mrp_workorder/07-shop-floor-workorder-menu-popup.png)

![Quality Check form displaying Production Order, Work Order, and Work Order Operation links](../../docs/assets/quality_mrp_workorder/10-quality-check-form-mo-operation.png)

![Shop Floor work-order card with Pass-Fail, Measure, and Worksheet inspection steps (desktop light)](../../docs/assets/quality_mrp_workorder/11-shop-floor-wo-quality-steps.png)

![Shop Floor compact Measure dialog modal (desktop light)](../../docs/assets/quality_mrp_workorder/12-shop-floor-measure-dialog.png)

![Control Points list showing Quality Points and Manufacturing Steps filter dropdown](../../docs/assets/quality_mrp_workorder/14-quality-points-manufacturing-filter.png)

![Shop Floor work-order card with quality inspection steps (desktop dark)](../../docs/assets/quality_mrp_workorder/22-shop-floor-wo-quality-steps.dark.png)

![Shop Floor work-order card with quality inspection steps (mobile 390x844)](../../docs/assets/quality_mrp_workorder/26-shop-floor-wo-quality-steps.mobile.png)
