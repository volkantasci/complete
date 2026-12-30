# Clean Apps Store, Exact Technical App Names & Timesheet Grid

This document describes the Complete Apps Store experience (`complete_apps_store`) and
the canonical AGPL-3.0-only Complete applications that replace Odoo 20 Community's
`to_buy=True` Enterprise placeholder cards directly inside the Apps screen and
Settings.

## Goals

1. **Zero EE upgrade marketing in Apps and Settings:** Users browsing **Apps** see
   only installable open-source Complete/OCA applications and Complete modules,
   never external `odoo.com/pricing` links, `to_buy=True` placeholder cards,
   `Enterprise website builder` sales copy, or purple `Enterprise` upsell badges.
   The only remaining `Upgrade` text on an installed card is Odoo's ordinary
   module-upgrade menu item, not an Enterprise sales link.
2. **Exact technical application names:** App-level EE technical names
   (`accountant`, `appointment`, `helpdesk`, `hr_appraisal`, `knowledge`,
   `marketing_automation`, `mrp_plm`, `mrp_workorder`, `planning`,
   `quality_control`, `sale_subscription`, `sign`, `social`, `stock_barcode`,
   `timesheet_grid`, `voip`, `web_studio`) are provided by Complete modules.
   `update_list()` clears `to_buy=False` and sets `license='AGPL-3'`; the Apps
   card shows a single **Activate** button with no duplicate engine card.
   Hidden infrastructure names `web_mobile` and `payment_sepa_direct_debit` are
   also provided locally. `sale_amazon` has no Complete counterpart; its EE
   placeholder is removed (not advertised as an Upgrade).
3. **Functional Settings Bridge:** Core Community `res.config.settings` toggles
   map to Complete/OCA equivalents: `module_account_budget` ->
   `complete_account_budget` (the 050 analytic budget + PO commitments module),
   `module_account_extract` -> `complete_account_ocr`, `module_hr_expense_extract`
   -> `complete_hr_expense_ocr`, `module_hr_recruitment_extract` ->
   `complete_hr_recruitment_ocr`, `module_currency_rate_live` ->
   `currency_rate_update`, `module_sale_commission` -> `sale_commission_oca`.
   `module_account_batch_payment` is provided natively by
   `addons/account_batch_payment`. Unavailable vendor stubs raise a clear local
   message instead of opening an external pricing popup.
4. **Full Timesheets Grid, Global Systray Timer & Validation (`timesheet_grid`):**
   Connects `web_grid`, `timer`, and `hr_timesheet` to deliver editable
   Day/Week/Month Project x Task and Employee x Project timesheet grids (with
   proportional bar charts, overtime variance badges, and previous-period
   carry-over), the global navbar Timesheets Systray timer popover (`Shift+R` /
   `Alt+Shift+R`, live ticking, Today's list, Copy-to-start, rounding), Merge
   Timesheets wizard, scheduled employee/approver reminder emails, and manager
   approval locks (`validated`, `action_validate_timesheet`,
   `action_invalidate_timesheet`, and **To Validate** Last Period / All Timesheets
   queues).

## How the catalog clean-up works

- **Install dependency:** `complete_apps_store` depends only on `base`, `web` and
  `base_setup` (not `web_enterprise`), so the Apps/Settings clean-up installs in
  any web stack.
- **Placeholder removal:** `_complete_sanitize_app_catalog()` unlinks every
  remaining `to_buy=True` `ir.module.module` record. It runs from
  `data/ir_module_catalog.xml` on install/upgrade and again after every
  `update_list()` (the **Update Apps List** button), so re-reading vendor
  manifests cannot re-introduce an Upgrade card.
- **Marketing copy:** the CE `website` summary *Enterprise website builder* is
  replaced with **Website builder** and its Turkish translation *Kurumsal web
  sitesi oluşturucu* with **Web sitesi oluşturucu** in every installed language.
  The clean-up re-runs in `_update_translations` and after non-installed manifest
  terms are loaded, because activating a language reloads manifest summaries
  (otherwise `l10n_tr` would restore the marketing translation after install).
- **Apps action filter:** the Apps action domain is merged with
  `('to_buy', '=', False)` as a second line of defence, and its `write()` override
  re-applies the merge if the action is edited later.
- **Views/assets:** the `odoo.com/pricing` anchors are stripped from the Apps
  kanban and module form; the Settings JS patch suppresses Enterprise badges and
  the vendor UpgradeDialog.

## Naming and direct replacement

| EE name / capability | Complete implementation | Surfaced as |
|---|---|---|
| App-level EE names (17) | Canonical Complete modules (`addons/<name>`) | Apps card `application=True` |
| `web_mobile`, `payment_sepa_direct_debit` | Local Complete modules (hidden/infrastructure) | Technical module name occupied; not an App card |
| `sale_amazon` | Not implemented | EE placeholder deleted; no app card, no Upgrade |
| `account_budget` (settings toggle) | `complete_account_budget` (050a analytic budgets + PO commitments) | Budget Management toggle installs the Complete module |
| `account_extract`, `hr_expense_extract`, `hr_recruitment_extract` | `complete_account_ocr`, `complete_hr_expense_ocr`, `complete_hr_recruitment_ocr` | OCR settings toggles |
| `currency_rate_live`, `sale_commission` | `currency_rate_update`, `sale_commission_oca` | Settings toggles |
| `purchase_accountant`, `mrp_accountant`, `account_followup`, `account_bank_statement_extract` feature set | `complete_purchase_accountant`, `complete_mrp_accountant`, `complete_account_followup`, `complete_bank_statement_ocr` | Feature modules inside the Accounting/OCR stack; no EE upgrade entry |

Feature-level modules keep the `complete_*` prefix unless they are application
entry points; user-visible Settings toggles and Apps cards are mapped to the
Complete implementation so no EE upgrade entry appears.

## Modules Covered

| Module | Display Name | Role |
|---|---|---|
| `complete_apps_store` | Complete Apps Store & Settings Bridge | Deletes `to_buy` EE placeholders, strips pricing links, neutralises EE app marketing summaries, removes Enterprise badges/UpgradeDialog, bridges Settings toggles to Complete/OCA |
| `timesheet_grid` | Timesheets | Editable grids, systray timer, Merge wizard, reminder crons, validation locks |
| `accountant` | Accounting | Clean-room accounting + OCA accounting modules + `complete_account_ocr`; includes budget settings bridge |
| `web_studio` | Studio | `complete_studio` + `complete_studio_ai` |
| `knowledge` | Knowledge | `document_knowledge` + `document_page*` + `complete_productivity_ai` |
| `helpdesk` | Helpdesk | Clean-room Helpdesk (+ optional `complete_helpdesk_ai`) |
| `hr_appraisal` | Appraisal | `complete_appraisal` |
| `marketing_automation` | Marketing Automation | `complete_marketing_automation` |
| `mrp_plm` | Product Lifecycle Management (PLM) | `complete_plm` |
| `mrp_workorder` | MRP II | Clean-room work orders / shop floor |
| `quality_control` | Quality | Clean-room Quality (+ optional `complete_operations_ai`) |
| `planning` | Planning | `complete_planning` |
| `sale_subscription` | Subscriptions | Clean-room Subscriptions (+ optional `complete_growth_ai`) |
| `sign` | Sign | `complete_sign` |
| `stock_barcode` | Barcode | Clean-room barcode / stock scanning |
| `appointment` | Appointments | Clean-room appointment scheduling |
| `social` | Social Marketing | Clean-room social marketing |
| `voip` | Phone | CE/Complete browser softphone + generic SIP/WebSocket providers (no hosted Phone Service/IAP) |
| `web_grid` | Grid View | Core `<grid>` view engine |

Back to the [roadmap](../../roadmap.md).