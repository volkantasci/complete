# Data Cleaning (`data_cleaning`)

Clean-room Odoo 20.0 AGPL-3 module extending Odoo 20 Community's `data_recycle` application shell with record deduplication, contextual manual merging, and rule-based field normalization (`auto_install: ["data_recycle"]`, sequence `135`).

## Features

- **Deduplication (`data_merge.*`):** Exact and case/accent-insensitive matching rules (many-to-one rules fall back to comparing the related record identity when the related model has no SQL-usable display name), transitive cluster consolidation, cross-company scoping, similarity scoring & threshold pruning, master election, side-by-side 3-section **Merge Details** dialog (`data_merge_details_dialog`), generic foreign-key / M2M / attachment / activity / follower / stored JSONB company-dependent merge engine that invalidates the cache and recomputes every stored computed field of the merge destination before flushing, specialized `res.partner` merge delegating to Community's partner merge wizard (blocking contacts tied to posted hashed accounting entries), and chatter audit logs.
- **Manual Merge (`ir.model`):** Toggle list-bound contextual **Merge** actions under **Configuration -> Manual Merge** (pre-enabled for Country, Country State, Partner Tags, and Industry).
- **Field Cleaning (`data_cleaning.*`):** Composable **Trim Spaces**, **Set Type Case**, **Format Phone** (via `phone_validation` with offline formatting fallback), and **Scrap HTML** rules with manual suggestion queue, explicit whitespace preview, automatic batch cleaning, and scheduled notifications.
- **Unified Shell:** Plugs directly into `data_recycle.menu_data_cleaning_root` and patches the `data_refresh_menu` cog-menu action to refresh Recycle, Field Cleaning, and Deduplication queues while preserving the selected search-panel rule.

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile touch) under `docs/assets/data_cleaning/`:

- **Deduplication Queue (Light, Dark & Mobile)**

  ![Deduplication Queue (Light)](../../docs/assets/data_cleaning/deduplication-queue.png)

  ![Deduplication Queue (Dark)](../../docs/assets/data_cleaning/deduplication-queue-dark.png)

  ![Deduplication Queue (Mobile)](../../docs/assets/data_cleaning/deduplication-queue.mobile.png)

- **Merge Details Dialog (Match Reasons, Fields, Related Records, Dark & Mobile)**

  ![Merge Details — Match Reasons](../../docs/assets/data_cleaning/deduplication-merge-details-match.png)

  ![Merge Details — Retained and Removed Fields](../../docs/assets/data_cleaning/deduplication-merge-details-fields.png)

  ![Merge Details — Moved Related Records](../../docs/assets/data_cleaning/deduplication-merge-details-relations.png)

  ![Merge Details (Dark)](../../docs/assets/data_cleaning/deduplication-merge-details-dark.png)

  ![Merge Details (Mobile)](../../docs/assets/data_cleaning/deduplication-merge-details.mobile.png)

- **Deduplication Rules & Manual Merge Configuration**

  ![Deduplication Rule Form](../../docs/assets/data_cleaning/deduplication-rule-form.png)

  ![Manual Merge Models List](../../docs/assets/data_cleaning/manual-merge-models-list.png)

- **Field Cleaning Queue, Rules & Recycle Integration**

  ![Field Cleaning Queue (Light)](../../docs/assets/data_cleaning/field-cleaning-queue.png)

  ![Field Cleaning Queue (Dark)](../../docs/assets/data_cleaning/field-cleaning-queue-dark.png)

  ![Field Cleaning Queue (Mobile)](../../docs/assets/data_cleaning/field-cleaning-queue.mobile.png)

  ![Field Cleaning Rule Form](../../docs/assets/data_cleaning/field-cleaning-rule-form.png)

  ![Field Cleaning Action Modal](../../docs/assets/data_cleaning/field-cleaning-action-modal.png)

  ![Recycle Records Queue](../../docs/assets/data_cleaning/recycle-records-queue.png)

## License

`AGPL-3.0-only`
