# Clean Apps Store, Exact Technical App Names & Timesheet Grid

This document describes the Complete Apps Store experience (`complete_apps_store`) and the
twelve AGPL-3.0-only canonical applications that replace Odoo 20 Community's `to_buy=True`
Enterprise placeholder cards directly inside the Apps screen and Settings.

## Goals

1. **Zero "Upgrade to Enterprise" prompts:** Users browsing **Apps** or **Settings** see only
   installable open-source Complete/OCA applications and real toggles — never external
   `odoo.com/pricing` buttons, `to_buy=True` stubs, or purple `"Enterprise"` upsell badges.
2. **Exact technical application names:** When an application is published under its standard
   Odoo technical name (`accountant`, `web_studio`, `timesheet_grid`, `knowledge`, `helpdesk`,
   `hr_appraisal`, `marketing_automation`, `mrp_plm`, `quality_control`, `planning`,
   `sale_subscription`, `sign`, plus `web_mobile`), Odoo's `ir.module.module.update_list()`
   automatically clears `to_buy=False` and sets `license='AGPL-3'`, presenting Complete's
   application with a single **Activate** button and no duplicate engine cards.
3. **Functional Settings Bridge:** Core Community `res.config.settings` toggles
   (`module_account_budget`, `module_account_extract`, `module_hr_expense_extract`,
   `module_hr_recruitment_extract`, `module_currency_rate_live`, `module_account_batch_payment`,
   `module_sale_commission`) map seamlessly to their Complete and OCA equivalents, while
   unavailable external vendor stubs raise a clear local message instead of opening an external
   pricing popup or failing with missing-module errors.
4. **Full Timesheets Grid, Global Systray Timer & Validation (`timesheet_grid`):** Connects
   `web_grid`, `timer`, and `hr_timesheet` to deliver editable Day/Week/Month Project × Task and
   Employee × Project timesheet grids (with proportional bar charts, overtime variance badges,
   and previous-period carry-over), the global navbar Timesheets Systray timer popover
   (`Shift+R` / `Alt+Shift+R`, live ticking, Today's list, Copy-to-start, rounding), Merge
   Timesheets wizard, scheduled employee/approver reminder emails, and manager approval locks
   (`validated`, `action_validate_timesheet`, `action_invalidate_timesheet`, and **To Validate**
   Last Period / All Timesheets queues).

## Modules Covered

| Module | Display Name | Capabilities Bundled |
|---|---|---|
| `complete_apps_store` | Complete Apps Store & Settings Bridge | Hides remaining `to_buy=True` stubs, strips `odoo.com/pricing` links, removes `"Enterprise"` badges and `UpgradeDialog` upsells, bridges Settings toggles to Complete/OCA |
| `web_grid` | Grid View | Core `<grid>` view engine (`type='grid'`, Day/Week/Month/Year ranges, sections, unavailability shading, frosted sticky rails, inline edit & drilldown, barchart, dark mode) |
| `timesheet_grid` | Timesheets | Editable `<grid>` views on My/All Timesheets & To Validate, global navbar Systray live timer (`timer.mixin`), Merge Timesheets wizard, Timesheets Assistant (`aw.rule`), reminder crons, manager validation lock |
| `accountant` | Accounting | Standalone clean-room Bank Matching (`addons/account_accountant`) + 19 OCA accounting modules + `complete_account_ocr` (ledgers, assets, MIS reports/budgets, payment orders, credit control, lock dates, live FX, OCR) |
| `web_studio` | Studio | `complete_studio` + `complete_studio_ai` |
| `knowledge` | Knowledge | `document_knowledge` + `document_page*` suite + `complete_productivity_ai` |
| `helpdesk` | Helpdesk | Standalone clean-room Helpdesk application (`addons/helpdesk`, optional AI bridge `complete_helpdesk_ai`) |
| `hr_appraisal` | Appraisal | `complete_appraisal` |
| `marketing_automation` | Marketing Automation | `complete_marketing_automation` |
| `mrp_plm` | Product Lifecycle Management (PLM) | `complete_plm` |
| `quality_control` | Quality | Standalone clean-room Quality application (`addons/quality` + `addons/quality_control`, optional AI bridge `complete_operations_ai`) |
| `planning` | Planning | `complete_planning` |
| `sale_subscription` | Subscriptions | Standalone clean-room Subscriptions application (`addons/sale_subscription`, optional AI bridge `complete_growth_ai`) |
| `sign` | Sign | `complete_sign` |

Back to the [roadmap](../../roadmap.md).
