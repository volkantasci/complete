<div align="center">

# Complete

**Free, clean-room AGPL-3.0 Enterprise-grade modules for Odoo 20.0 Community Edition**

[![CI](https://github.com/volkantasci/complete/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/volkantasci/complete/actions/workflows/ci.yml)
[![License: AGPL-3.0-only](https://img.shields.io/badge/License-AGPL--3.0--only-blue.svg)](LICENSE)
[![Odoo 20.0 CE](https://img.shields.io/badge/Odoo-20.0%20Community-714B67.svg)](docker/versions.env)
[![Modules](https://img.shields.io/badge/Co--Installed%20Modules-331-2ea44f.svg)](docs/delivery-history.md)
[![Provenance](https://img.shields.io/badge/Clean--Room%20Provenance-219%2F219-017E84.svg)](provenance/README.md)
[![Track A-UX](https://img.shields.io/badge/Track%20A--UX%20Parity-40%2F40%20Slices%20%C2%B7%20730%2F730%20Scenarios-success.svg)](docs/delivery-history.md)
[![R1 EE Refresh](https://img.shields.io/badge/R1%20EE%20Refresh-8%2F8%20Batches%20Delivered-007EC6.svg)](docs/delivery-history.md)
[![Turkish i18n](https://img.shields.io/badge/T%C3%BCrk%C3%A7e%20i18n-T%C3%BCm%20Mod%C3%BCller%20%C3%87evrildi-2ea44f.svg)](docs/modules/i18n-rollout.md)

[Quick Start](#quick-start) · [Current State](#current-state) · [Product Suites](#whats-included) · [Screenshots](#screenshots) · [Architecture](#repository-layout) · [Clean-Room Process](docs/process.md) · [Roadmap](docs/roadmap.md)

</div>

---

**Complete** rebuilds the functionality, visual polish, and daily workflows of Odoo Enterprise as free, open-source modules for **Odoo 20.0 Community Edition** — complemented by Odoo 20.0 ports of [OCA](oca/SOURCES.md) modules, preserved LGPL-3 upstream connectors, self-hosted AI & OCR through the separate [`volkantasci/odoo-ai-gateway`](https://github.com/volkantasci/odoo-ai-gateway) service, and full Türkiye statutory accounting & payroll compliance.

- **100% Clean-Room & Auditable:** Zero Odoo Enterprise source code. Every original module in `addons/` is built from clean-room behavioural specifications or public regulations, tracked with an individual [provenance record](provenance/README.md) (`219/219`), and automatically checked for line overlap (`ratio <= 0.05`, `longest_run < 5`). R1-refreshed modules keep their original verified records until the wave-end provenance refresh.
- **Visual & UX Parity (Track A-UX):** Verified across desktop light mode, desktop dark mode, and mobile touch (`390×844`, `0px` horizontal overflow) with Material Symbols iconography and zero vendor upsells, IAP credit walls, or upgrade banners.
- **Full-Suite Co-Install Verified:** All **`331` modules** (`219` `addons/` + `109` `oca/` + `3` `upstream/`) + `l10n_tr` are installed together and tested on every push across 6 parallel GitHub Actions CI shards. R2 is pushed to `origin/main` (code tip `574c8b30`; follow-up docs on top); R3 is pushed as well (code tip `eecd4bbf`; R3 docs `984f5e12`). CI run `52728859094` for `574c8b30` and R3 run `52764377572` for `984f5e12` are **`6/6` GREEN** (checks, erp-modules, web-shell, gantt-core, gantt-attendance, gantt-holidays); docs-only follow-ups pass the checks job. The previous baseline run `52500202329` at `080c692f` was also 6/6 green. Issue #3 mobile layout follow-up (`ae8b5694`), owner terminology corrections (`81bd5d48`) and a planning_field_service reschedule fix (`7bb6f4e3`, merge `12510423`) are pushed; CI run `52832793353` is **6/6 GREEN**. Credit Note terminology follow-up (`0d6b270d`) followed; CI run `52935990068` for `67b0d681` is **6/6 GREEN**.
- **R1 EE Parity Refresh (`20261223`):** 85 existing `addons/` modules had Enterprise changes in the `20261223` refresh, split into eight per-batch delta spec packages. **All 8 batches are delivered locally** (`041`, `042`, `044`, `045`, `046`, `047` published; `043` and `048` spec-approved and merged into local main `528df007`, pushed as part of R2 (`f3297d3d`)). Known gaps are documented per batch: `043` (access-domain bullets of R3, part of R4, shared-engine R25/R26, R22 reference-only, R20 radio/tour N/A) and `048` (VoIP R45–R55/R57–R61/R63/R64 out of scope by owner decision 2026-12-30 — hosted Phone Service/IAP/PBX excluded; softphone-only baseline keeps R56/R62; R14 reference-only). Combined integration suites on local main: `048` 12-module 181/0/0; `043` 20-module (optional bridges + dashboard) 160/0/0.
- **R2 Wave (2026-12-29):** Turkish localization **T0 + T1 complete** (157/157 T1 modules plus T0 and pilots; 258 `tr.po` files in the repo, [rollout inventory](docs/modules/i18n-rollout.md)); **`049` original workcenter costing module** merged (`complete_workcenter_costing`, `track: original`); accounting close-out **050 delivered**: `complete_purchase_accountant` chunks 1–2 (accrual wizard + PO button + Bills To Receive/Billed Not Received lists + settings + at-date pivot), `complete_mrp_accountant` settings bridge, `complete_account_followup` (partner totals, invoice/batch reminders, TR mutabakat PDF, optional cron, thin on OCA credit control), AI Gateway + `complete_bank_statement_ocr` bank-statement OCR, and 3 seeded finance dashboards (`complete_spreadsheet_dashboard_finance`); combined 050 modules 140/0/0 (with `account_reports` and `mis_builder_budget`); all planned 050 items are delivered locally; hygiene tests for industrial and website Helpdesk bridges merged; **apps catalog/naming hardening** (`0d2d101e`): `complete_apps_store` no longer requires `web_enterprise`, deletes every EE `to_buy` placeholder, neutralises the CE `website` app summary, and maps the Budget Management toggle to `complete_account_budget`; the 17 EE app names are Complete apps (`sale_amazon` has no Complete counterpart, so its placeholder is removed rather than advertised).
- **R3 Translation Wave (2026-12-30):** **all remaining Turkish translations complete** — the last **73 modules / 5,975 source terms** (T2 15 + excluded 58) translated in nine buckets, 73/73 `validate` OK and 100% Odoo-POT coverage, all imported into the scratch DB `local_all_r2` with Turkish labels spot-checked; repo-wide **331 `tr.po`** files (219 `addons/` + 109 `oca/` + 3 `upstream/`), inventory missing **0** (T0 18/18, T1 234/234, T2 18/18, excluded 58/58). Pushed to `origin/main` (code tip `eecd4bbf`; R3 docs `984f5e12`); CI run `52764377572` is **`6/6` GREEN**; all translations are AI-authored and native-speaker/owner review is pending. Owner terminology decisions of 2026-12-30 applied in `81bd5d48`: Helpdesk Ticket = **Talep**, Social = **Sosyal Medya**, Spreadsheet = **Hesap Tablosu**, Dashboard = **Pano**; finance-dashboard summary now uses Hesap Tablosu Panosu. Credit Note resolved by the owner on 2026-12-31 and applied in `0d6b270d`: **İade Faturası** on accounting/helpdesk surfaces (helpdesk_account, documents_account, account_accountant malformed msgid split, complete_account_ocr selection labels), while the hr_payroll credit-note payslip flag keeps **Alacak Notu**. GitHub issues re-checked: `#3` remaining mobile UI/layout feedback, `#6` awaiting reporter details, `#7` owner decision (no comments/labels/closes made).
- **Issue #3 Mobile Follow-up (2026-12-30):** Documents and Sign mobile layouts fixed for the reporter's 390×844 LTR/RTL feedback, merged locally at `ae8b5694` (Documents `39e130cc`, Sign `f917129e`). **Documents:** two-row mobile topbar with all three view buttons plus a full-screen Info overlay/close; compact preview bar with always-visible Close, icon actions and a single-line pinned action; edge-to-edge viewer; prev/next moved to the top with RTL-mirrored chevrons; RTL card icon/title alignment and hit-testable star; local file-type tiles for non-PDF/non-image cards. **Sign:** template cards stack cleanly on mobile; Template Editor mobile breadcrumb/back with RTL-mirrored arrow; PDF pages centered/fit with the full last page reachable above the bottom sheet. Chrome 390×844 LTR and real Arabic RTL tests added; `/documents` 24 tests and `/sign` 20 tests pass, `make gate` 781, WOA reviews 100/100. Paid third-party `om_file_preview`/universal preview is deferred by owner decision. Owner terminology corrections (`81bd5d48`: Helpdesk Ticket = Talep, Social = Sosyal Medya) and a planning_field_service reschedule fix (`7bb6f4e3`, merge `12510423`) followed; all pushed and CI run `52832793353` is **6/6 GREEN**. `#3` reply posted (2026-12-30); reporter confirmed the mobile/PDF fixes on 2026-12-31 and the issue was **closed** (image thumbnail suggestion noted as a separate enhancement).
- **Issue Fix Wave (2026-12-31):** `#1` stock_barcode fixed in `af9d32a3` (merge `9b01258c`; priority 20 on both barcode kanban views so standard Inventory Overview/Transfers kanban win by default, explicit barcode actions unchanged; root menu `web_icon`; WOA `20261231-132526-2bb57f`, 4 files +123/-1, tests 6584->6590; `/stock_barcode` + `/stock_barcode_mrp` 41 tests 0 failed/errors). `#2` web_studio fixed in backend `2783bb19` (merge `ea897186`; normalize/dedupe/stale xpath, action `views`, report Sources parent walk, same-anchor order; WOA `20261231-132529-3b7d20`, 5 files +460/-91, tests 6584->6592) and frontend `bff6a78e`..`a155f97d` (merge `a687da09`; selectedNode refresh + list `column_invisible`, embedded standard section action with New/Model facet/view switcher/help, report hover/selection + code pane, drag/move, full Existing Fields, nested-field exclusion, wider drop targets, notebook drop hooks; WOA `20261231-132531-eabb7e`, 15 files +1254/-99, tests 6584->6599); `/web_studio` 32 tests 0 failed/errors, Hoot 28 tests passed. `#3` image thumbnails implemented in `60c250b5` (merge `7731d617`; PNG/JPEG/GIF/WebP canvas thumbnails persisted via `update_thumbnail`; WOA `20261231-132533-4ecbea`, 5 files +281/-19, tests 6584->6585; `/documents` 25 tests 0 failed/errors). All four reviews 100/100 TRUSTED WITH NOTES; `make gate` 781 + static gates; pushed; CI run `52955669541` is **6/6 GREEN**; fixed-reply comments posted (`#1` 8254083095, `#2` 8254083446) and both left open for reporter confirmation; `#3` image-thumbnail follow-up comment posted (8254083786).
- **GitHub Issue Fixes:** `#4` (Documents debug TypeError) and `#5` (Knowledge embedded views) fixed and **closed**; `#3` PDF/mobile rendering fixed, reporter confirmed on 2026-12-31 and the issue is **closed**; the image-thumbnail suggestion from `#3` was implemented afterwards; `#1` (stock_barcode Inventory/Transfers kanban + app icon) and `#2` (web_studio 12 bugs) were fixed and pushed on 2026-12-31 (see the Issue Fix Wave bullet); `#6` (Knowledge mobile layout) not reproduced on the candidate — mobile LTR/RTL regression tests added, no product CSS change, awaiting reporter details; `#7` mirror/backup offer, read-only proposal request posted 2026-12-30 awaiting reply; reporter comments posted 2026-12-31 (`#1` 8254083095, `#2` 8254083446); `#1`, `#2`, `#6` and `#7` remain open for reporter/owner confirmation.
- **AI/OCR Policy:** All AI/OCR features use the owner's [`volkantasci/odoo-ai-gateway`](https://github.com/volkantasci/odoo-ai-gateway) service; missing AI/OCR capabilities are developed in that repository, not in `complete`. Complete ships the Odoo-side integration modules (`complete_ai_gateway`, `complete_ocr`, `complete_account_ocr`, `complete_hr_expense_ocr`, `complete_hr_recruitment_ocr`, and the domain copilots).

---

## Current State

Local `main` @ `a687da09` (Odoo 20.0 Community Edition; R1 refresh reference build `20261223`; R2, R3, issue #3, terminology, planning, Credit Note and issue-fix follow-ups pushed to `origin/main`; R2 CI run `52728859094`, R3 CI run `52764377572` for `984f5e12`, follow-up CI run `52832793353` for `12510423`, Credit Note CI run `52935990068` for `67b0d681` and issue-fix CI run `52955669541` for `a687da09` are 6/6 green):

| Metric | Value |
|---|---|
| **Total Co-Installed Modules** | **`331`** (`219` `addons/` + `109` `oca/` + `3` `upstream/`) |
| **Provenance Records** | **`219 / 219`** (`100%`, `python -m tools.check_provenance`); R1-refreshed modules keep their original records pending the wave-end provenance refresh |
| **Track A-UX Verified Slices** | **`40 / 40` PASS**, **`730 / 730`** acceptance scenarios |
| **R1 EE Parity Refresh** | **`8 / 8` batches delivered locally**: `041`, `042`, `044`, `045`, `046`, `047` published (59 modules, 274 delta acceptance scenarios); `043` (14 modules) and `048` (12 modules) spec-approved and merged locally — known gaps: `043` R3 partial / R4 partial / R25–R26 shared-engine / R22 reference-only / R20 N/A; `048` VoIP R45–R55/R57–R61/R63/R64 out of scope by owner decision 2026-12-30 (hosted Phone Service/IAP/PBX excluded; softphone-only baseline with R56/R62 delivered), R14 reference-only, R44 demo test skipped; combined suites on main: 043 160/0/0, 048 181/0/0 |
| **Turkish Localization (R2 + R3)** | **All tiers complete**: 331 `tr.po` files in repo (219 `addons/` + 109 `oca/` + 3 `upstream/`); inventory 328/328 addons+oca modules, **missing 0** (T0 18/18, T1 234/234, T2 18/18, excluded 58/58); R3 translated the final 73 modules / 5,975 source terms with 73/73 `validate` OK, 100% POT coverage and DB import + rendered-label spot checks; all AI-authored, native-speaker/owner review pending |
| **Original Module `049`** | `complete_workcenter_costing` merged (workcenter cost components, Workcenter Cost Analysis report, Live Workcenter Cost; `track: original` provenance) |
| **Accounting Close-out (050)** | **Delivered:** `complete_purchase_accountant` chunks 1–2 (accrual wizard + PO smart button + Bills To Receive/Billed Not Received lists/menus + purchase accrual settings + at-date pivot aggregates), `complete_mrp_accountant` settings bridge, `complete_account_followup` (partner follow-up totals, invoice/batch reminders, TR Cari Hesap Mutabakat Formu PDF, optional daily cron; thin on OCA `account_credit_control` + `account_reports`), 050b AI Gateway `bank_statement` OCR + `complete_bank_statement_ocr`, 3 seeded finance dashboards (`complete_spreadsheet_dashboard_finance`), `complete_account_budget` (analytic budgets/revision, achieved actuals, signed PO commitments, over-budget on budget/line/PO, Budget Report/menu/PO shortcut; 13 tests, WOA 67/0/0, overlap 0.0188 PASS); combined 050+followup+budget modules on main 140/0/0 (with `account_reports` and `mis_builder_budget`). **Deferred:** online bank sync/loans/multi-country |
| **Apps Catalog (R2 follow-up)** | No EE `Upgrade` placeholders (all `to_buy` records removed); CE `website` app summary neutralised to **Website builder**; 17 EE app names + `web_mobile`/`payment_sepa_direct_debit` provided locally; Budget Management toggle -> `complete_account_budget`; `sale_amazon` has no Complete counterpart and is not offered (no Upgrade card) |
| **GitHub Issues** | `#4`, `#5`, `#3` closed; `#1` (stock_barcode) and `#2` (web_studio, 12 items) fixed, pushed and reply-posted 2026-12-31, open awaiting reporter confirmation; image thumbnails from `#3` suggestion implemented and commented; `#6` awaiting reporter environment details; `#7` awaiting concrete mirror proposal |
| **GitHub Actions CI** | **R2 `6 / 6` GREEN** for code `574c8b30` (run `52728859094`: checks, erp-modules, web-shell, gantt-core, gantt-attendance, gantt-holidays); previous baseline `52500202329` at `080c692f` also 6/6 green; **R3 `6 / 6` GREEN** for `984f5e12` (run `52764377572`: all six jobs; R3 code tip `eecd4bbf` pushed); **follow-up 6/6 GREEN** for `12510423` (run `52832793353`: all six jobs; issue #3 mobile + terminology + planning fix); **Credit Note 6/6 GREEN** for `67b0d681` (run `52935990068`: all six jobs; Credit Note commit `0d6b270d` + docs); **issue-fix wave 6/6 GREEN** for `a687da09` (run `52955669541`: all six jobs; #1/#2/#3 fixes) |

---

## Screenshots

All screenshots below are captured directly from Complete running on Odoo 20.0 Community Edition.

| Enterprise Shell & Home Menu (Light) | Native Dark Mode |
|---|---|
| ![Home Menu](docs/assets/web_shell/01-home-menu.png) | ![Home Menu Dark](docs/assets/web_shell/13-home-dark.png) |

| Dynamic Accounting Reports (`account_reports`) | Planning-Unified Field Service (`planning_field_service`) |
|---|---|
| ![Balance Sheet](docs/assets/account_reports/01-balance-sheet.png) | ![Field Service Schedule](docs/assets/planning_field_service/01-planning-schedule-gantt.png) |

| HR Payroll Timeline Dashboard (`hr_payroll`) | Master Production Schedule (`mrp_mps`) |
|---|---|
| ![Payroll Dashboard](docs/assets/hr_payroll/dashboard.png) | ![Master Production Schedule](docs/assets/mrp_mps/mps_grid.png) |

| Preparation Display (`pos_enterprise`) | Customer Order Tracking Display (`pos_order_tracking_display`) |
|---|---|
| ![Preparation Display](docs/assets/pos_enterprise/preparation_display_live.png) | ![Order Tracking Display](docs/assets/pos_order_tracking_display/order_tracking_display.png) |

| Employee Referral Dashboard (`hr_referral`) | Reseller Commission Plans (`partner_commission`) |
|---|---|
| ![Referral Dashboard](docs/assets/hr_referral/referral_dashboard.png) | ![Commission Plans](docs/assets/partner_commission/commission_plans.png) |

| Referral Analysis (`hr_referral`) | Recruitment Application Analysis (`hr_recruitment_reports`) |
|---|---|
| ![Referral Analysis](docs/assets/hr_referral/referral_analysis.png) | ![Application Analysis](docs/assets/hr_recruitment_reports/application_analysis.png) |

| Equity Cap Table (`equity`) | ESG Dashboard (`esg`) |
|---|---|
| ![Equity Cap Table](docs/assets/equity/equity_cap_table.png) | ![ESG Dashboard](docs/assets/esg/esg_dashboard.png) |

| ESG HR Sex Parity (`esg_hr`) | ESG HR Fleet Commuting (`esg_hr_fleet`) |
|---|---|
| ![ESG HR Sex Parity](docs/assets/esg_hr/esg_hr_sex_parity.png) | ![ESG HR Fleet Commuting](docs/assets/esg_hr_fleet/esg_hr_fleet_commuting.png) |

| Intrastat Goods Report (`account_intrastat`) | Databases Fleet (`databases`) |
|---|---|
| ![Intrastat Goods Report](docs/assets/account_intrastat/intrastat_goods_report.png) | ![Databases Fleet](docs/assets/databases/databases_list.png) |

| Functional Groups (`mail_enterprise`) | Social Push Post (`social_push_notifications`) |
|---|---|
| ![Functional Groups](docs/assets/mail_enterprise/functional_group.png) | ![Social Push Post](docs/assets/social_push_notifications/social_push_post.png) |

| Helpdesk After-Sales Settings (`helpdesk_sale`) | Helpdesk Ticket Bridges (`helpdesk`) |
|---|---|
| ![After-Sales Settings](docs/assets/helpdesk_bridges/02-helpdesk-team-after-sales-settings.png) | ![Ticket Bridges](docs/assets/helpdesk_bridges/03-helpdesk-ticket-bridges-overview.png) |

| Helpdesk Refund Wizard (`helpdesk_account`) | Ticket-to-Lead Wizard (`crm_helpdesk`) |
|---|---|
| ![Refund Wizard](docs/assets/helpdesk_bridges/07-helpdesk-account-refund-wizard.png) | ![Ticket to Lead](docs/assets/helpdesk_bridges/06-helpdesk-ticket-to-lead-wizard.png) |

| Field Service Planning (`helpdesk_planning_field_service`) | Portal Ticket Links (`helpdesk_account`) |
|---|---|
| ![Field Service Planning](docs/assets/helpdesk_bridges/14-helpdesk-fsm-planning-slot-form.png) | ![Portal Ticket Links](docs/assets/helpdesk_bridges/16-helpdesk-portal-ticket-links.png) |

| Dark Mode Ticket Bridges | Mobile After-Sales Settings (`helpdesk_sale`) |
|---|---|
| ![Dark Mode Ticket Bridges](docs/assets/helpdesk_bridges/17-helpdesk-ticket-bridges-overview.dark.png) | ![Mobile After-Sales Settings](docs/assets/helpdesk_bridges/21-helpdesk-team-after-sales.mobile.png) |

---

## What's Included

| Domain | Key Capabilities & Modules | Guide |
|---|---|---|
| **Platform & Views** | Enterprise Home Menu & top bar (`web_enterprise`), Dark Mode, Mobile Bridge (`web_mobile`, `hr_mobile`, `pos_hr_mobile`), Interactive Gantt (`web_gantt` + Events/Attendances/Time Off), Editable Grid (`web_grid`), Cohort (`web_cohort`), Map (`web_map`), Interactive Spreadsheets (`spreadsheet_edition*`), Clean Apps Store (`complete_apps_store`) | [Platform Views](docs/modules/platform/platform_views.md) |
| **Finance & Accounting** | Dynamic Financial Reports (`account_reports`, cash basis, spreadsheets, Tax Returns, Audit Working Files), ISO 20022 `pain.001`/SEPA SDD (`account_iso20022`, `account_sepa_direct_debit`), Batch Payments, Bank Matching (`account_accountant`), 3-Way Match, Inter-Company Rules, Fiscal Categories, Automatic Transfers, Consolidation, Analytic Grid + 25 OCA Finance modules | [Accounting](docs/modules/accounting.md) |
| **Türkiye Statutory (`l10n_tr`)** | Full 9/9 Nilvera e-Fatura/e-Arşiv/e-İrsaliye parity (`upstream/` + clean-room bridges), MSUGT Statements, Legal Books, TCMB EVDS FX Rates, Inflation/FX Revaluation, Cheques, e-Beyanname XML (GİB v134.0), e-Defter XBRL-GL, and Turkish Statutory Bordro (5510 SGK, 193 GVK, Law 7566, MUHSGK). Owner decision (2026-12-26): no separate SMMM sign-off is required; the checklist is an internal regulatory verification record, and GİB live portal acceptance awaits an owner test account (no live calls) | [SMMM Checklist](docs/modules/l10n_tr/smmm_review_checklist.md) |
| **HR & Payroll** | Full Payroll engine (`hr_payroll`, `hr_payroll_account`, SEPA `pain.001` SALA), Interactive Salary Configurator & Public Offer Portal (`hr_contract_salary`), Attendance/Expense/Fleet/Documents Payroll bridges, Appraisals (`hr_appraisal*`), Approvals (`approvals*`), HR Sign (`hr_sign*`), and HR Automations | [People](docs/modules/people/people.md) |
| **HR Referral, Recruitment Reports & Reseller Commissions** | Employee Referral app (`hr_referral`: onboarding, dashboard, rewards, alerts, tracked sharing, campaigns, reports), Recruitment Application Analysis & Hiring Velocity reports (`hr_recruitment_reports`), Reseller Commission Plans/Rules, partner grades and sale/account/purchase commission tracking (`partner_commission`) | [Referral](addons/hr_referral/README.md) · [Reports](addons/hr_recruitment_reports/README.md) · [Commissions](addons/partner_commission/README.md) |
| **Equity & ESG** | Corporate governance cap table, securities, valuation and UBO portal (`equity`), carbon accounting and CSRD/VSME disclosure app (`esg`), HR sex parity/pay gap and Fleet commuting bridges (`esg_hr`, `esg_hr_fleet`) | [Equity](addons/equity/README.md) · [ESG](addons/esg/README.md) · [ESG HR](addons/esg_hr/README.md) · [ESG HR Fleet](addons/esg_hr_fleet/README.md) |
| **Compliance, Imports & SaaS** | EU Intrastat goods/services reports (`account_intrastat`), SAF-T export/import (`account_saft`, `account_saft_import`), guided accounting import (`account_base_import`), OFX/QIF bank statement importers (`account_bank_statement_import_ofx`, `account_bank_statement_import_qif`), generic external-tax interface (`account_external_tax`), UNSPSC catalog (`product_unspsc`), hosted database fleet manager + OAuth2 SSO (`databases`, `databases_auth`), enterprise Discuss/Website/eCommerce dashboard (`mail_enterprise`, `website_enterprise`, `website_sale_dashboard`), standards-based Web Push (`social_push_notifications`) | [Compliance](addons/account_intrastat/README.md) · [Imports](addons/account_base_import/README.md) · [Databases](addons/databases/README.md) · [Social Push](addons/social_push_notifications/README.md) |
| **Operations & Supply Chain** | Master Production Schedule (`mrp_mps`), Manufacturing Cost Analysis & Work Order Employee Costing (`mrp_account_enterprise`, `mrp_subcontracting*`, `mrp_workorder_hr_account`), original Workcenter Costing (`complete_workcenter_costing`: cost components, Workcenter Cost Analysis, Live Workcenter Cost — R2 `049`), Shop Floor Kiosk (`mrp_workorder`), PLM (`mrp_plm`), Barcode Scanner (`stock_barcode*`), Quality (`quality*`), Maintenance, Stock Enterprise (`stock_enterprise` Warehouse Analysis & Transfers Map) + 33 OCA Operations modules | [Operations](docs/modules/operations/operations.md) · [Workcenter Costing](docs/modules/operations/workcenter_costing.md) |
| **Services & Field Service** | Project Enterprise Gantt & Resource Forecasting (`project_enterprise*`, `project_forecast`, `sale_planning`), Planning-Unified Field Service (`planning_field_service*` with Live Map, Haversine travel bars, custom Worksheets, Equipment & Stock), Timesheet Grid (`timesheet_grid`, `sale_timesheet_enterprise`), Shift Planning (`planning`), Helpdesk & SLA (`helpdesk`, `website_helpdesk*`) | [Services](docs/modules/services/services.md) |
| **Productivity & Studio** | 3-Pane Drive Documents Hub (`documents` + 18 cross-app `documents_*` bridges), Knowledge Wiki (`knowledge`, `website_knowledge`), e-Signature (`sign`), Meeting Rooms & Tablet Kiosk (`room`), Data Cleaning (`data_cleaning`), Custom Worksheets (`worksheet`), Visual App/View/Report Builder (`web_studio`, `website_studio`) | [Productivity](docs/modules/productivity/productivity.md) · [Studio](docs/modules/studio/studio.md) |
| **Growth & Omnichannel** | Subscriptions (`sale_subscription*`), Rental (`sale_renting*`), Marketing Automation Flow Builder (`marketing_automation`), Appointments (`appointment`), Social Marketing (`social`, `event_social`), VoIP Softphone (`voip`), Reception Frontdesk (`frontdesk`), WhatsApp Business (`whatsapp*`) + 18 OCA Growth modules | [Growth](docs/modules/growth/growth.md) |
| **Point of Sale & Displays** | Preparation Display touchscreen board (`pos_enterprise`), Restaurant Kitchen Display (`pos_restaurant_preparation_display`), public Customer Order Tracking (`pos_order_tracking_display`), kiosk Self-Order paper alerts (`pos_self_order_preparation_display`), online-payment confirmation bridge (`pos_online_payment_self_order_preparation_display`), SMS/WhatsApp order notifications (`pos_enterprise_sms_whatsapp`), and Customer Settle Due (`pos_settle_due`) | [Preparation Display](addons/pos_enterprise/README.md) |
| **AI & OCR (via `odoo-ai-gateway`)** | All AI/OCR capabilities use [`volkantasci/odoo-ai-gateway`](https://github.com/volkantasci/odoo-ai-gateway); missing AI/OCR capabilities are developed there, not in `complete`. Complete ships the Odoo-side `complete_ai_gateway` (HMAC webhooks, chatter copilot, prompt templates, audit logs) and `complete_ocr` (vendor bills, expenses, recruitment CVs) plus domain copilots (`complete_{helpdesk,productivity,operations,growth,studio}_ai`) | [AI Gateway](docs/modules/ai/complete_ai_gateway.md) · [OCR](docs/modules/ai/complete_ocr.md) |
| **Türkçe Arayüz (i18n)** | Turkish localization for Complete's own clean-room addons and OCA modules: **all tiers complete** — 331 `tr.po` files, 328/328 inventory modules (T0 18, T1 234, T2 18, excluded 58), missing 0; R3 translated the final 73 modules / 5,975 source terms with Odoo-POT coverage validation, 73/73 `validate` OK and DB import + rendered-label evidence. All translations are AI-authored and need native speaker / owner spot review | [i18n Rollout](docs/modules/i18n-rollout.md) · [Glossary](docs/modules/i18n-terms-tr.md) |

For the full phase-by-phase and slice-by-slice verification ledger, see [Delivery History](docs/delivery-history.md) and the [Roadmap](docs/roadmap.md).

---

## Repository Layout

```text
complete/
├── addons/         # 219 clean-room AGPL-3.0-only & statutory modules
├── oca/            # 109 Odoo 20.0 ports of OCA modules (see oca/SOURCES.md)
├── upstream/       # 3 preserved LGPL-3 upstream modules (l10n_tr_nilvera*)
├── provenance/     # 219/219 per-module clean-room provenance YAML records
├── docker/         # Pinned Odoo 20.0 CE container & Postgres 17 compose stack
├── tools/          # Static gates (headers, manifests, sources, provenance, links, pytest)
└── docs/           # Architecture, process, licensing, module guides & screenshots
```

---

## Quick Start

### Run Locally with Docker / Podman Compose

```bash
cp docker/.env.example docker/.env
docker compose --env-file docker/versions.env --env-file docker/.env -f docker/compose.yaml up -d
```

Open `http://localhost:8069` and install the modules you need from **Apps**, or initialize a database directly via CLI:

```bash
docker compose --env-file docker/versions.env --env-file docker/.env -f docker/compose.yaml run --rm odoo \
  odoo -d complete_dev -i web_enterprise,accountant,account_reports,hr_payroll,mrp_mps --stop-after-init
```

### Developer Quality Gates

```bash
ruff check .
pytest -q
python -m tools.check_headers
python -m tools.check_manifests
python -m tools.check_sources
python -m tools.check_provenance
python -m tools.check_docs_links
```

---

## Documentation & Governance

- [Clean-Room Process](docs/process.md) & [Isolation Model](docs/isolation.md) — how Track A-UX separates specification, blind implementation, and verification
- [Provenance Ledger](provenance/README.md) — per-module spec hashes, verifier sessions, overlap metrics, and approvals
- [Delivery History](docs/delivery-history.md) & [Roadmap](docs/roadmap.md) — completed waves (`40/40` Track A-UX slices; R1 EE refresh `8/8` batches delivered locally), all-tier Turkish localization (331 `tr.po`), issue #3 mobile follow-up, owner terminology corrections and planning reschedule fix (CI run `52832793353` 6/6 green), open GitHub issues (`#3`, `#6`, `#7`), and upcoming work (`E5b`–`E8`, `F`, `G`)
- [Licensing Policy](docs/licensing.md) & [Module Authoring Guide](docs/module-authoring.md) — what may enter the repository and how modules are structured
- [Contributing](CONTRIBUTING.md) · [Code of Conduct](CODE_OF_CONDUCT.md) · [Security Policy](SECURITY.md)

---

## License & Trademark

Complete is licensed under the **GNU Affero General Public License, version 3 only (`AGPL-3.0-only`)** — see [LICENSE](LICENSE). Ported OCA modules in `oca/` and upstream modules in `upstream/` retain their upstream `AGPL-3.0` or `LGPL-3.0` licences (tracked in [oca/SOURCES.md](oca/SOURCES.md)). Files in `docker/` derive from the official Odoo Docker recipe under `LGPL-3.0`; see [docker/NOTICE.md](docker/NOTICE.md).

Odoo is a trademark of Odoo S.A. Complete is an independent open-source project and is not affiliated with or endorsed by Odoo S.A.
