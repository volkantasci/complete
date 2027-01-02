# Project Subscriptions (`project_sale_subscription`)

Clean-room Odoo 20.0 AGPL-3 auto-install bridge linking projects and analytic accounts to recurring subscription orders.

- **Dependencies:** `project`, `sale_subscription`, `sale_project`
- **Auto-Install:** Yes (`['project', 'sale_subscription']`, `application: False`)

## What it adds

- **Subscription count on projects and analytic accounts:** `project.project.subscription_count` and `account.analytic.account.subscription_count` count subscription orders whose `project_id` points at the project or whose lines carry the account in `analytic_distribution`.
- **Smart buttons:** a **Subscriptions** stat button on the project form and on the analytic account form (hidden when zero) opens the subscription list filtered with the same domain.
- **Subscription order action:** `sale.order.action_view_project_subscriptions` opens the subscriptions of the order's project; `sale.order._compute_project_ids` also reports the project assigned to a subscription order.

## Notes

- The public evidence is `account.analytic.account.subscription_count` declared by Enterprise `project_sale_subscription`; the project button and order action are documented extensions of this clean-room bridge (see `docs/modules/services/ee2_subscription_bridges.md`).
- The link is derived from existing fields (project -> analytic account -> subscription lines); no new relation or migration.
- `tr.po` translations are deferred (NOT DONE in this pass).
