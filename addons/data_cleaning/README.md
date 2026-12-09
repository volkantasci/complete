# Data Cleaning (`data_cleaning`)

Extends Odoo 20 Community's `data_recycle` application shell with record deduplication, contextual manual merging, and rule-based field normalization.

## Features
- **Deduplication (`data_merge.*`):** Exact and case/accent-insensitive matching rules, transitive cluster consolidation, cross-company scoping, similarity scoring & threshold pruning, master election, side-by-side 3-section **Merge Details** dialog (`data_merge_details_dialog`), generic foreign-key / M2M / attachment / activity / follower / JSONB company-dependent merge engine, specialized `res.partner` merge delegating to Community's partner merge wizard (blocking contacts tied to posted hashed accounting entries), and chatter audit logs.
- **Manual Merge (`ir.model`):** Toggle list-bound contextual **Merge** actions under **Configuration -> Manual Merge** (pre-enabled for Country, Country State, Partner Tags, and Industry).
- **Field Cleaning (`data_cleaning.*`):** Composable **Trim Spaces**, **Set Type Case**, **Format Phone** (offline via `phone_validation`), and **Scrap HTML** rules with manual suggestion queue, whitespace preview, automatic batch cleaning, and scheduled notifications.
- **Unified Shell:** Plugs directly into `data_recycle.menu_data_cleaning_root` and patches the `data_refresh_menu` cog-menu action to refresh Recycle, Field Cleaning, and Deduplication queues while keeping the selected search-panel rule.
