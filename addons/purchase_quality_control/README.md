# Purchase Quality (`purchase_quality_control`)

Auto-installed bridge (`auto_install: True`) linking **Quality Control** (`quality_control`) and **Purchase** (`purchase`).

- **Dependencies:** `quality_control`, `purchase`
- **License:** AGPL-3

## Capabilities

- Computes the vendor quality pass-rate percentage (`quality_rate`) and displays a **Quality Rate** smart button on confirmed Purchase Orders opening the supplier's quality checks (`action_see_quality_rate()`).
- Automatically hides the button when a vendor has no recorded quality checks (`quality_check_count == 0`) and restricts both `quality_rate` and `quality_check_count` visibility strictly to Quality Users (`quality.group_quality_user`).

## Screenshots

![Confirmed Purchase Order showing Quality Rate smart button for Quality Users](../../docs/assets/purchase_quality_control/16-purchase-order-quality-rate.png)
