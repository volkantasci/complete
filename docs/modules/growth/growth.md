# Growth & Commercial Suite (Phase 8)

Phase 8 delivers Subscriptions, Sales Commissions, Rental Management, Marketing Automation,
CRM/Sales/Delivery/POS extensions, and AI Commercial Copilot on Odoo 20 Community.

## Modules Included

### Ported OCA Growth Modules (`oca/`, 18 modules)

#### Native Odoo 20.0 Upstream (11 modules)

| Module | Upstream Repo | Capabilities |
|---|---|---|
| `crm_project_task` | `OCA/crm` | Create and link project tasks directly from CRM opportunities |
| `crm_stage_probability` | `OCA/crm` | Automatic opportunity probability updates by pipeline stage |
| `delivery_package_number` | `OCA/delivery-carrier` | Track package counts on stock pickings and shipping workflows |
| `delivery_state` | `OCA/delivery-carrier` | Carrier delivery tracking status lifecycle on stock transfers |
| `pos_config_logo` | `OCA/pos` | Per-shop custom branding logo in Point of Sale |
| `sale_commercial_partner` | `OCA/sale-workflow` | Commercial partner grouping and reporting on sales orders |
| `sale_order_archive` | `OCA/sale-workflow` | Archiving support on sales orders |
| `sale_order_line_menu` | `OCA/sale-workflow` | Dedicated Sales Order Lines menu and analysis views |
| `sale_order_split_strategy` | `OCA/sale-workflow` | Configurable strategies for splitting sales orders |
| `sale_order_type` | `OCA/sale-workflow` | Order types controlling sequence, journal, warehouse, and workflow defaults |
| `sales_team_security` | `OCA/sale-workflow` | Team-scoped visibility rules on sales records |

#### Ported 19.0 → 20.0 (7 modules)

| Module | Upstream Repo | Capabilities |
|---|---|---|
| `subscription_oca` | `OCA/contract` | Recurring subscriptions, templates, MRR tracking, pause/resume, automated invoicing, close reasons |
| `subscription_oca_rating` | `OCA/contract` | Customer satisfaction ratings on recurring subscriptions |
| `commission_oca` | `OCA/commission` | Fixed and sectioned commission plans, agent settlements, and settlement reports |
| `account_commission_oca` | `OCA/commission` | Automatic invoice-line agent commissions and vendor bill settlement generation |
| `sale_commission_oca` | `OCA/commission` | Sales order line commission tracking propagated to invoices |
| `sale_commission_pricelist_oca` | `OCA/commission` | Pricelist and pricelist-rule specific commission overrides |
| `hr_commission_oca` | `OCA/commission` | Link internal HR employees as commission agents |

### Original Complete AGPL-3.0-only Applications (`addons/`, 3 modules)

1. **`complete_rental`** — Standalone Product & Equipment Rental application:
   - Configurable rentable products (`is_rentable`, fleet capacity `rental_fleet_qty`, daily late-return fee, and multi-tier hourly/daily/weekly/monthly pricing rules `complete.rental.pricing`).
   - Automatic optimal tier selection, real-time overlapping-date fleet capacity validation, pickup & return lifecycle with automatic late-return fee calculation, calendar view, and one-click `account.move` invoicing.
2. **`complete_marketing_automation`** — Multi-Step Marketing Automation application:
   - Model-agnostic audience campaigns (`complete.marketing.campaign`) with Odoo domain segmentation, multi-step delayed workflows (`complete.marketing.step` supporting chatter notes, messages, and scheduled activities), participant enrollment & opt-out handling, and per-step execution trace logs (`complete.marketing.trace`).
3. **`complete_growth_ai`** — Self-hosted AI Commercial Copilot via `complete_ai_gateway`:
   - `crm.lead`: AI Lead Qualification Score (0–100), deal rationale, and next-best-action recommendation.
   - `sale.order`: AI customer follow-up draft and contextual upsell/cross-sell suggestions.
   - `sale.subscription`: AI churn risk classification and renewal/expansion playbook.

## Verification

All 21 Phase 8 modules are co-installed and verified with `tr_TR` active against Odoo 20 Community.

Back to the [roadmap](../../roadmap.md).
