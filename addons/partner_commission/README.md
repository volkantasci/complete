# Reseller Commissions (`partner_commission`)

Reseller commission plans, partner grades, sale and purchase commission
tracking. Depends on `purchase`, `partnership`, `sale_subscription` and
`website_crm_partner_assign`.

## Provides

- Commission Plans (`commission.plan`) and ordered Commission Rules
  (`commission.rule`) with product category, optional product, optional sale
  order template, optional pricelist, rate, capped flag and maximum
  commission. Plans open from CRM -> Commission Plans.
- Partner Grade extension with a Default Commission Plan selector, and a
  partner-level Commission Plan selector in the Partner Assignment tab.
- CRM lead, sale order, sale order line, account move, account move line and
  purchase order commission tracking, including credit-note reversal and
  capped commission handling.
- Sale, subscription, order-log and commission report models, a commission
  plan data product, access groups and views for plans, grades, partners,
  orders, reports and settings.

## Dependencies

`purchase`, `partnership`, `sale_subscription`, `website_crm_partner_assign`.
The five OCA `*_commission*_oca` modules in this repository are used as
reference implementations only and are not modified or replaced.

## Screenshots

- [Commission Plans](../../docs/assets/partner_commission/commission_plans.png)
- [Commission Plan Form](../../docs/assets/partner_commission/commission_plan_form.png)

## Provenance

Clean-room implementation for slice 036-wave-d8-hr-referral-reports from the
slice specification (`complete-specs/slices/036-wave-d8-hr-referral-reports`).
