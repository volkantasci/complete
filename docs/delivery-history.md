# Complete — Delivery History & Verification Ledger

Complete is developed incrementally in verified phases and clean-room **Track A-UX** slices on Odoo `20.0` Community. Every slice passes isolated behavioural specification (`spec_lint`), blind clean-room implementation, dual fresh-DB Odoo 20 testing, automated line-overlap verification (`ratio <= 0.05`, `longest_run < 5`), desktop light/dark and mobile touch visual verification, owner approval, and full-repo GitHub Actions CI (`6/6` shards).

For forward priorities, see the [Roadmap](roadmap.md). For clean-room methodology, see [Process](process.md) and [Provenance](../provenance/README.md).

---

## Current Baseline (`main` @ `54904cea` + Wave E5a `039`)

| Metric | Value |
|---|---|
| **Total Co-Installed Modules** | **`324`** (`212` `addons/` + `109` `oca/` + `3` `upstream/`) |
| **Provenance Records** | **`212 / 212`** (`100%` verified by `tools/check_provenance.py`) |
| **Track A-UX Verified Slices** | **`40 / 40` PASS** |
| **Cumulative Acceptance Scenarios** | **`730 / 730` PASS** |
| **GitHub Actions CI** | **`6 / 6` GREEN** (`checks`, `erp-modules`, `web-shell`, `gantt-core`, `gantt-attendance`, `gantt-holidays`) |

---

## Foundation & Domain Phases (`0`–`9`)

| Phase | Scope | Status | Guide |
|---|---|---|---|
| **0 — Foundation** | Repository governance, clean-room isolation layers, provenance/manifest/link tooling, pinned Odoo 20 image, CI matrix | Done | [Process](process.md) |
| **Pilot (`000`)** | End-to-end clean-room reference slice (`timer`) | Done | [Timer](modules/timer.md) |
| **1 — Platform** | Web shell (`web_enterprise`), dark theme, mobile bridge (`web_mobile`, `hr_mobile`, `pos_hr_mobile`), Gantt views (`web_gantt`, Events/Attendances/Time Off), Grid, Cohort, Map, Interactive Spreadsheets | Done | [Platform Views](modules/platform/platform_views.md) |
| **2 — AI & OCR** | Self-hosted `odoo-ai-gateway` (Admin UI built; deployment pending), `complete_ai_gateway`, `complete_ocr`, `complete_account_ocr`, `complete_hr_expense_ocr`, `complete_hr_recruitment_ocr` | Done | [AI Gateway](modules/ai/complete_ai_gateway.md), [OCR](modules/ai/complete_ocr.md) |
| **3 — Finance & Türkiye** | 25 OCA 20.0 accounting modules + 3 LGPL-3 upstream Nilvera e-Fatura/e-Arşiv/e-İrsaliye modules + 8 Türkiye statutory modules (`complete_l10n_tr_*` with offline GİB v134.0 & e-Defter XBRL-GL validation; awaits SMMM sign-off) | Built & Verified | [Accounting](modules/accounting.md), [SMMM Checklist](modules/l10n_tr/smmm_review_checklist.md) |
| **4 — Services** | 23 OCA Services modules (Helpdesk, Field Service, Project & Timesheet extensions) + AI & planning companions | Done | [Services](modules/services/services.md) |
| **5 — Productivity** | 16 OCA DMS/Knowledge modules + Sign, Meeting Rooms, and Productivity AI | Done | [Productivity](modules/productivity/productivity.md) |
| **6 — Operations** | 33 OCA Operations modules (MRP/MPS, Quality, Maintenance, WMS) + PLM, MRP Gantt, and Operations AI | Done | [Operations](modules/operations/operations.md) |
| **7 — People** | OCA HR extensions + Approvals, Appraisals, and Türkiye Statutory Bordro (`complete_l10n_tr_payroll`, MUHSGK GİB XSD validated) | Done | [People](modules/people/people.md) |
| **8 — Growth** | 18 OCA Growth modules (Commissions, CRM, Delivery, POS Logo, Sales) + Rental, Marketing Automation, Growth AI | Done | [Growth](modules/growth/growth.md) |
| **9 — Studio** | Declarative custom apps, view/model extensions, automations, addon ZIP export, AI schema architect | Done | [Studio](modules/studio/studio.md) |

---

## Track A-UX Visual & UX Parity Waves (`40 / 40` Slices PASS)

### Waves A, B & C (`003`–`023` — `21/21` Slices, `344/344` Scenarios)

| Wave | Slices | Included Modules | Result |
|---|---|---|---|
| **Wave A** | `003`–`013` (11 slices) | `stock_barcode`, `mrp_workorder`, `web_grid`, `timesheet_grid`, `web_cohort`, `web_map`, `spreadsheet_edition*`, `web_studio`, `sign`, `planning`, `knowledge`, `helpdesk`, `sale_subscription`, `quality`, `quality_control`, `account_accountant`, `accountant`, `documents` | **11/11 PASS** (`133/133` scenarios) |
| **Wave B** | `014`–`018` (5 slices) | `appointment`, `voip`, `social`, `frontdesk`, `whatsapp`, `complete_consolidation`, `account_batch_payment`, `account_direct_debit`, `account_sepa_direct_debit`, `payment_sepa_direct_debit` ([guide](modules/wave_b_clean_room_apps.md)) | **5/5 PASS** (`82/82` scenarios) |
| **Wave C** | `019`–`023` (5 slices) | `hr_appraisal`, `approvals`, `marketing_automation`, `mrp_plm`, `sale_renting`, `room`, `data_cleaning`, `worksheet`, `quality_control_worksheet`, `maintenance_worksheet` | **5/5 PASS** (`129/129` scenarios) |
| **Quick Win** | `023b` (1 slice) | `l10n_tr_nilvera_edispatch_quality`, `l10n_tr_nilvera_einvoice_subscription_sale` (Türkiye `9/9` EE parity), `phonenumbers` in venv, 12 superseded legacy `complete_*` retired | **PASS** (`15/15` scenarios) |

### Wave E — Cross-App Integration Bundles (`E1a`–`E4` + `E5a` — `8/8` Slices, `160/160` Scenarios)

| Slice | Bundle | Modules | Verification |
|---|---|---|---|
| `025` | **E1a** — Website Helpdesk, Knowledge, Docs & Studio | `website_helpdesk*` (6), `website_knowledge`, `website_documents`, `website_studio` (9) | **25/25** scenarios, **23/23** screens PASS |
| `026` | **E1b** — Website Rental, Subscriptions & Events | `website_sale_renting`, `website_sale_subscription`, `event_enterprise`, `event_social` (4) | **18/18** scenarios, **21/21** screens PASS |
| `027` | **E2** — Documents Hubs | `documents_account*`, `documents_approvals`, `documents_fleet`, `documents_hr*`, `documents_product`, `documents_project*`, `documents_sign` (14) | **23/23** scenarios, **26/26** screens PASS |
| `027b` | **E2b** — Documents & Spreadsheet | `documents_spreadsheet*` (3), `spreadsheet_dashboard_documents` (4 — **Wave E2 100%**) | **18/18** scenarios, **22/22** screens PASS |
| `028` | **E3** — Ops, MRP, Quality & Maintenance Bridges | `maintenance_enterprise`, `mrp_maintenance`, `mrp_subcontracting_quality`, `mrp_workorder_plm`, `purchase_*quality*`, `quality_mrp*`, `quality_repair`, `stock_fleet_enterprise` (11) | **21/21** scenarios, **26/26** screens PASS |
| `028b` | **E3b** — Stock Barcode Bridges | `stock_barcode_{fleet,mrp,mrp_subcontracting,product_expiry,quality_control,quality_mrp}` (6 — **Wave E3 100%**) | **16/16** scenarios, **24/24** screens PASS |
| `029` | **E4** — Sign, Approvals & HR Bridges | `approvals_purchase*`, `hr_sign`, `hr_recruitment_sign`, `whatsapp_sign`, `documents_hr_sign`, `hr_appraisal_{skills,survey}`, `base_automation_hr` (9) | **17/17** scenarios, **26/26** screens PASS |
| `039` | **E5a** — Helpdesk Bridges | `crm_helpdesk`, `helpdesk_sale`, `helpdesk_account`, `helpdesk_holidays`, `helpdesk_mail_plugin`, `helpdesk_planning_field_service`, `helpdesk_stock`, `helpdesk_stock_account`, `helpdesk_repair`, `helpdesk_sale_loyalty`, `website_helpdesk_sale_loyalty`, `helpdesk_sms` (12; 4 Helpdesk-Timesheet candidates + 2 prerequisites deferred to E5b) | **22/22** scenarios, **22/22** screens PASS |

### Wave D — Core Enterprise Engines & Applications (`D1`–`D10` — `10/10` Slices, `211/211` Scenarios)

| Slice | Wave | Modules | Verification |
|---|---|---|---|
| `024` | **D1** — Dynamic Accounting Reports | `account_reports`, `account_reports_cash_basis`, `account_reports_spreadsheet` (3) | **34/34** scenarios, **40/40** screens PASS |
| `030` | **D2** — Accounting Core Engines | `account_iso20022`, `account_3way_match`, `account_inter_company_rules`, `account_fiscal_categories`, `account_transfer`, `analytic_enterprise` (6) | **34/34** scenarios, **29/29** screens PASS |
| `031` | **D3** — Project Enterprise & Forecast | `project_enterprise`, `project_enterprise_hr`, `project_forecast`, `sale_project_enterprise`, `sale_planning`, `sale_project_forecast`, `project_timesheet_forecast` (7; retired `complete_project_gantt`) | **28/28** scenarios, **27/27** screens PASS |
| `032` | **D4** — Planning-Unified Field Service | `sale_timesheet_enterprise`, `planning_field_service*` (7) (8 total; retired `complete_worksheet`, retained `oca/fieldservice*`) | **20/20** scenarios, **29/29** screens PASS |
| `033` | **D5** — HR Payroll & Salary Configurator | `hr_payroll`, `hr_payroll_account`, `hr_contract_salary`, `hr_payroll_{attendance,expense,fleet}`, `hr_payroll_account_iso20022`, `documents_hr_payroll` (8; retired `oca/payroll*`, migrated `complete_l10n_tr_payroll`) | **21/21** scenarios, **29/29** screens PASS |
| `034` | **D6** — MRP MPS, Costing & Stock Enterprise | `mrp_mps`, `mrp_account_enterprise`, `mrp_subcontracting_enterprise`, `mrp_subcontracting_account_enterprise`, `mrp_workorder_hr_account`, `stock_enterprise` (6; full OCA coexistence) | **16/16** scenarios, **23/23** screens PASS |
| `035` | **D7** — POS Displays, Notifications & Customer Settle Due | `pos_enterprise`, `pos_restaurant_preparation_display`, `pos_order_tracking_display`, `pos_self_order_preparation_display`, `pos_online_payment_self_order_preparation_display`, `pos_enterprise_sms_whatsapp`, `pos_settle_due` (7; Kitchen Display, Customer Order Tracking, kiosk paper alerts, SMS/WhatsApp, Settle Due; full `pos_hr_mobile`/`pos_config_logo`/`web_mobile` coexistence) | **13/13** scenarios, **22/22** screens PASS |
| `036` | **D8** — HR Referral, Recruitment Reports & Partner Commission | `hr_recruitment_reports`, `hr_referral`, `partner_commission` (3; full HR Recruitment + OCA commission coexistence) | **13/13** scenarios, **23/23** screens PASS |
| `037` | **D9** — Equity & ESG | `equity`, `esg`, `esg_hr`, `esg_hr_fleet` (4; Equity/ESG apps + auto-install HR/Fleet bridges, full `account_reports`/`knowledge`/`survey`/`hr`/`fleet`/`hr_payroll` coexistence) | **14/14** scenarios, **23/23** screens PASS |
| `038` | **D10** — Compliance Imports & SaaS | `account_intrastat`, `account_saft`, `account_saft_import`, `account_base_import`, `account_bank_statement_import_ofx`, `account_bank_statement_import_qif`, `account_external_tax`, `product_unspsc`, `databases`, `databases_auth`, `mail_enterprise`, `website_enterprise`, `website_sale_dashboard`, `social_push_notifications` (14; compliance/import apps + six auto-install bridges, full `account_reports`/`documents`/`social`/`website`/`l10n_tr` coexistence) | **18/18** scenarios, **29/29** screens PASS |

---

Back to [README](../README.md) or [Roadmap](roadmap.md).
