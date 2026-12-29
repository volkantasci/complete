# Complete — Delivery History & Verification Ledger

Complete is developed incrementally in verified phases and clean-room **Track A-UX** slices on Odoo `20.0` Community. Every slice passes isolated behavioural specification (`spec_lint`), blind clean-room implementation, dual fresh-DB Odoo 20 testing, automated line-overlap verification (`ratio <= 0.05`, `longest_run < 5`), desktop light/dark and mobile touch visual verification, owner approval, and full-repo GitHub Actions CI (`6/6` shards).

For forward priorities, see the [Roadmap](roadmap.md). For clean-room methodology, see [Process](process.md) and [Provenance](../provenance/README.md).

---

## Current Baseline (`main` @ `080c692f` — R1 EE Parity Refresh `20261223` + GitHub issue fixes)

| Metric | Value |
|---|---|
| **Total Co-Installed Modules** | **`324`** (`212` `addons/` + `109` `oca/` + `3` `upstream/`) |
| **Provenance Records** | **`212 / 212`** (`100%` verified by `tools/check_provenance.py`); R1-refreshed modules keep their original records until the wave-end provenance refresh (owner policy 2026-12-26) |
| **Track A-UX Verified Slices** | **`40 / 40` PASS** |
| **Cumulative Acceptance Scenarios** | **`730 / 730` PASS** |
| **R1 EE Parity Refresh** | **`6 / 8` batches published** (`041`, `042`, `044`, `045`, `046`, `047` — `59` modules; `274` delta acceptance scenarios); **`043` and `048` not started** (`26` modules) |
| **GitHub Issue Fixes** | `#4`, `#5` **CLOSED**; `#3`, `#6` **OPEN** awaiting reporter confirmation (`#6` test-only, no product CSS fix) |
| **GitHub Actions CI** | **`6 / 6` GREEN** (`checks`, `erp-modules`, `web-shell`, `gantt-core`, `gantt-attendance`, `gantt-holidays`) |

CI at the current baseline: run [`52500202329`](https://github.com/volkantasci/complete/actions/runs/52500202329) **6/6 GREEN** at `080c692f` (attempt 2 after the known `web_enterprise` `test_A116` dark-theme pixel flake; the local targeted run passed and the failed job was rerun).

---

## Foundation & Domain Phases (`0`–`9`)

| Phase | Scope | Status | Guide |
|---|---|---|---|
| **0 — Foundation** | Repository governance, clean-room isolation layers, provenance/manifest/link tooling, pinned Odoo 20 image, CI matrix | Done | [Process](process.md) |
| **Pilot (`000`)** | End-to-end clean-room reference slice (`timer`) | Done | [Timer](modules/timer.md) |
| **1 — Platform** | Web shell (`web_enterprise`), dark theme, mobile bridge (`web_mobile`, `hr_mobile`, `pos_hr_mobile`), Gantt views (`web_gantt`, Events/Attendances/Time Off), Grid, Cohort, Map, Interactive Spreadsheets | Done | [Platform Views](modules/platform/platform_views.md) |
| **2 — AI & OCR** | All AI/OCR features use the owner's [`volkantasci/odoo-ai-gateway`](https://github.com/volkantasci/odoo-ai-gateway) service (Admin UI built; deployment pending); missing AI/OCR capabilities are developed in that repository, not in `complete`. Odoo-side integration: `complete_ai_gateway`, `complete_ocr`, `complete_account_ocr`, `complete_hr_expense_ocr`, `complete_hr_recruitment_ocr` | Done | [AI Gateway](modules/ai/complete_ai_gateway.md), [OCR](modules/ai/complete_ocr.md) |
| **3 — Finance & Türkiye** | 25 OCA 20.0 accounting modules + 3 LGPL-3 upstream Nilvera e-Fatura/e-Arşiv/e-İrsaliye modules + 9 Türkiye statutory modules (`complete_l10n_tr_*` with offline GİB v134.0 & e-Defter XBRL-GL validation). Owner decision of 2026-12-26: no separate SMMM sign-off is required; GİB live portal acceptance still awaits an owner test account | Built & Verified | [Accounting](modules/accounting.md), [SMMM Checklist](modules/l10n_tr/smmm_review_checklist.md) |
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

## Wave R1 — EE Parity Refresh (reference build `20261223`, baseline `20261106`)

The R1 refresh targets 85 existing `addons/` modules with Odoo Enterprise changes between builds `20261106` and `20261223`, split into eight per-batch delta specification packages (maintained in the private specification repository; each delta names its baseline slice packages). Batches are implemented in isolated worktrees, verified independently, and published to `origin/main` with full CI. R1-refreshed modules keep their original provenance records until the wave-end provenance refresh (owner policy 2026-12-26; spec errata and provenance handled together at wave end). **`043` and `048` are not started** (no delta spec package yet).

| Batch | Modules | Spec & independent verification | Published / CI |
|---|---|---|---|
| **041** — accounting reports & bank matching | 8: `account_accountant`, `account_reports`, `account_reports_cash_basis`, `accountant`, `account_batch_payment`, `account_direct_debit`, `account_transfer`, `payment_sepa_direct_debit` | Spec package hash `d214e98e666713824886bad1afc574b710c7dbeea2af2082fc450c26532bce91`. Verifier round 2 **PASS** (candidate `a855d95a`): 58/58 scenarios (D1–D58), 8/8 screens (S1–S8), combined eight-module fresh-DB suite 94 tests / 0 failed / 0 errors; `make gate` 765 passed; ruff clean | **Closed / published**; pushed `complete/main` `9ec17bad`; CI `51564930652` **6/6 GREEN** (`checks`, `gantt-core`, `gantt-holidays`, `gantt-attendance`, `erp-modules`, `web-shell`) |
| **042** — accounting interfaces, compliance & platform | 9: `account_iso20022`, `account_intrastat`, `account_saft`, `databases`, `l10n_tr_nilvera_edispatch_quality`, `data_cleaning`, `approvals_purchase`, `esg`, `maintenance_worksheet` | Spec package hash `03cba7c1ace85f11cd1b808eee4d4b9225649ea38a58c87e887f04701a2a6c26`. Verifier round 2 **PASS** (candidate `7a70e992`): 22/22 scenarios, 4/4 screens (S1–S4), combined nine-module fresh-DB suite 122 tests / 0 failed / 0 errors; opt-in `intrastat_screens` 2/2; `make gate` 765 passed; ruff clean | **Closed / published** at `7a70e992`; CI `51954329663` **6/6 GREEN** |
| **043** — documents, sign, knowledge & websites | 14: `documents`, `documents_account`, `documents_hr`, `documents_hr_payroll`, `documents_project`, `documents_project_sale`, `documents_spreadsheet`, `sign`, `hr_recruitment_sign`, `spreadsheet_edition`, `knowledge`, `website_helpdesk`, `website_helpdesk_livechat`, `website_knowledge` | **Not started** — no delta spec package yet; `043` delta-spec analysis was launched under R2 (2026-12-29) | **Pending** |
| **044** — HR payroll, appraisal & referral | 9: `hr_payroll`, `hr_contract_salary`, `hr_payroll_account`, `hr_payroll_account_iso20022`, `hr_payroll_attendance`, `hr_payroll_expense`, `hr_appraisal`, `hr_appraisal_survey`, `hr_referral` | Spec package hash `125b62cf65982a08d12905c86e33613fda923c0751b211dbdc0f86b68f2c2ef9`. Verifier round 2 (candidate `5a7f89ca`) **REWORK** for G1 (web-form `date_from` string crash); G1 fix (`a082b6d6`) verified **PASS** in round 2 addendum — 93 scenarios A1–A93 (A25/A54 partial residual), 7 screen groups (58 reference captures represented across delivered and baseline assets), combined nine-module fresh-DB suite 155 tests / 0 failed / 0 errors; `make gate` 765 passed; ruff clean | **Closed / published** at `aef6f0e4`; CI `52176169172` **6/6 GREEN** (after `gantt-holidays` AccessError fix `a8434817`) |
| **045** — planning, field service, sales & rental | 11: `planning`, `planning_field_service`, `planning_field_service_sale_stock`, `planning_field_service_sale_timesheet`, `planning_field_service_sale_timesheet_barcodes`, `sale_planning`, `sale_timesheet_enterprise`, `sale_renting`, `website_sale_renting`, `website_sale_subscription`, `appointment` | Spec package hash `b0d6e2a455169971e6708b32d8094da46730fde28c1003512de22a5913288f04`. Verifier round 1 (candidate `37148223`) **REWORK** for F1 (portal signature submit literal `{{ }}` -> 404) and F2 (global Planning URL-date patch); rework `86c65531` merged `74302a13` verified **PASS** in round 1 addendum — F1–F5 closed, 44 scenarios A1–A44 (A3 partial — client-side duration-Gantt progress code-inspected; A44 visual not checked), combined 13-module fresh-DB suite 178 tests / 0 failed / 0 errors; `make gate` 765 passed; ruff clean. CI integration fixes: `1af71495` (`project_forecast` print title + FSM timesheet delegation) and `0ba2e78c` (planning UI popover test hardening, test-only) | **Closed / published** at `8a487904`; CI `52292098007` **6/6 GREEN** (after failed runs `52273300448` and `52283599230`) |
| **046** — project, MRP, quality & barcode | 15: `project_enterprise`, `project_timesheet_forecast`, `mrp_account_enterprise`, `mrp_mps`, `mrp_plm`, `mrp_workorder`, `mrp_workorder_hr_account`, `mrp_workorder_plm`, `quality`, `quality_control`, `quality_control_worksheet`, `quality_mrp`, `stock_barcode`, `stock_barcode_mrp`, `stock_barcode_product_expiry` | Spec package hash `b746090e62dc432153b5bc3cc91c72db4ca76d2c0967fe0cb6809c7eb0b56081`. Verifier round 1 **PASS** (candidate `e42ad43e`): 28/28 scenarios (A1–A28), 6/6 screens (S1–S6); 15-module fresh-DB suite 179 tests / 0 failed / 0 errors; on-demand browser suite 114 tests; `make gate` 765 passed; ruff clean. Clean-room overlap tool not run by verifier (manual diff review; gate checks passed). CI fix `64de346f` (A4 access error + A25 ambient batch group) | **Closed / published** at `0f7736bf`; CI `51985847278` **6/6 GREEN** (after failed run `51975141882`) |
| **047** — Gantt, timesheet, shell & studio | 7: `hr_attendance_gantt`, `hr_gantt`, `hr_holidays_gantt`, `timesheet_grid`, `web_enterprise`, `web_studio`, `worksheet` | Spec package hash `21f512977afe61cf17a5eea40c41bad4bf14fb6b763fdd390eab58ba00d78c23`. Verifier round 1 **PASS** (candidate `fe400210`): A1–A29, 12 screen groups / 21 PNGs, independent runs 28 + 136 + 92 + 9 + 3 + 3 + 4 tests; follow-ups `46720437` (F1/F2) and `a19b70b0` (F1-T1, test-only) verified **PASS** in addendum at `cd093b8c`; combined seven-module suite 985 tests on `fe400210` (`0 failed, 0 errors`); A8/R7/R8.3/R6.5 deferred, A19/A20 reference-only; `make gate` 765 passed; ruff clean | **Closed / published** at `cd093b8c`; CI `52381373453` **6/6 GREEN** (047 runs `52375812659` on `fe400210` and `52380160981` on `a88964b2` also succeeded) |
| **048** — POS, helpdesk, social, voice & subscriptions | 12: `pos_enterprise`, `pos_restaurant_preparation_display`, `helpdesk`, `helpdesk_mail_plugin`, `helpdesk_planning_field_service`, `helpdesk_stock`, `frontdesk`, `whatsapp`, `marketing_automation`, `social`, `sale_subscription`, `voip` | **Not started** — no delta spec package yet | **Pending** |

### Provenance status (R1 refresh)

- **Existing records unchanged:** all 212 `provenance/*.yaml` records remain authoritative for the baseline slices; R1-refreshed modules keep their original verified records until the wave-end provenance refresh (owner policy 2026-12-26). No refreshed clean-room record is written yet because required evidence is not available in the coordination/WOA artifacts:
  - refreshed **line-overlap measurements** (`overlap.ratio`, `overlap.longest_run`, `overlap.reviewed_matches`): no R1 verifier report records a `provenance_check` run; the 046 verifier explicitly records the clean-room overlap tool as NOT CHECKED;
  - **per-session identifiers** for the R1 implementer and verifier sessions: the coordination record and WOA runs hold agent names and run IDs only, and no dedicated session IDs are recorded for the R1 sessions;
  - **implementer audit-log SHA-256** (`audit_log_sha256`): no isolation audit-log file covers the R1 period (the coordination audit store runs through 2026-11-26);
  - **`escape_test` evidence** for the R1 sessions: no R1 isolation/escape check is recorded.
  Because every required key must be backed by evidence, no `provenance/*.yaml` record was modified; the existing records stay valid for the baseline slices and `python -m tools.check_provenance` passes.
- **Evidence that does exist for the R1 refresh:** delta spec package ids and package SHA-256 values, the Enterprise reference build (`20261223`), independent verifier PASS reports with scenario/screen/test totals, WOA run IDs for implementer/verifier streams, and GitHub Actions CI runs (6/6 green) for each published batch.
- **Issue-fix commits** (`#3`/`#4`/`#5`/`#6`) are deltas on existing verified modules; they add no new modules and therefore no new provenance records. They are recorded in the ledger above with their commits, audit runs, reviews and CI runs.
- **AI/OCR modules:** `complete_ai_gateway` and `complete_ocr` remain `track: original` records pointing at the external [`volkantasci/odoo-ai-gateway`](https://github.com/volkantasci/odoo-ai-gateway) service contract; missing AI/OCR capabilities are developed in that repository, not here.

### GitHub issue fixes (Documents, Knowledge, Sign)

| Issue | State | Fix / evidence |
|---|---|---|
| **#4** — Documents debug-mode `TypeError: type is not a function` | **CLOSED** | `documents_details_panel.js` uses `t.any().optional()`; new Chrome test opens `/odoo/documents` in OWL dev mode; fixed in `0ecdde42` (merged `d3f6c747`); CI `52329888968` **6/6 GREEN** |
| **#5** — Knowledge embedded views (Kanban/List/Card/Calendar) | **CLOSED** | Unbound `onSelected` callbacks in `embedded_view.xml`/`view_link.xml`/`knowledge_sidebar_row.xml`; embedded `<View>` now passes `views` + `selectRecord`/`createRecord` and isolates `env.config`; Knowledge article 750px width cap removed per issue request; Chrome tests for embedded list/kanban New, open, Edit, Remove; fixed in `0ecdde42` (merged `d3f6c747`) |
| **#3** — Documents preview/PDF, Sign PDF rendering | **OPEN** — awaiting reporter confirmation | Initial fix in `0ecdde42` (`d3f6c747`): Document preview uses the native browser PDF viewer; Sign PDF.js gets `cMapUrl`/`cMapPacked`/`standardFontDataUrl`/`wasmUrl`/`useSystemFonts`. Follow-up `ad66cef4`: non-Latin filenames use RFC 6266 `Content-Disposition` (`filename*=UTF-8''…`); uploaded PDF cards get client-side PDF.js thumbnails via `/documents/document/<id>/update_thumbnail`; `documents` 0/0/9 tests. Follow-up `4a38bd46`: Sign PDF canvas + 2D context pinned LTR under RTL UIs (`/*rtl:ignore*/`), Chrome RTL regression test proven RED before / GREEN after; `sign` 0/0/12 tests. Combined `documents,sign,knowledge` on `080c692f`: 42/0/0. Pushed `080c692f`; CI `52500202329` 6/6 green (attempt 2 after the known `web_enterprise` `test_A116` dark-theme pixel flake) |
| **#6** — Knowledge mobile layout | **OPEN** — awaiting reporter confirmation | **Not reproduced** on candidate at 463×811 and 390×844 in LTR and Arabic RTL (probes + dev server: no horizontal overflow; wrapper has no max-width; sidebar/panel fixed inside viewport; reporter screenshot matches an RTL drawer mid-slide or a different/older bundle). **Test-only** change `8afe70c7` adds `TestKnowledgeMobileUi` mobile LTR/RTL regression tests (2 tests; full knowledge 25/0/0); **no product CSS fix**. Pushed `080c692f`; CI `52500202329` 6/6 green |

### R2 — Hygiene, Turkish localisation and original work (approved 2026-12-29)

Owner-approved R2 order: hygiene/tests/docs+provenance -> Turkish localization -> workcenter costing (`049`, original feature) -> remaining R1 batches (`043` then `048`) -> targeted accounting close-out; hardware/IoT work after a real device list.

- **Turkish localization:** Odoo CE core already ships official Turkish translations; the untranslated surface is Complete's own clean-room `addons/` (**190 modules without `i18n/tr.po`**) plus **58 `oca/` modules** (76 modules already ship `tr.po`: 22 `addons/`, 51 `oca/`, 3 `upstream/`). R2 track started on 2026-12-29 with an inventory, reusable validation tooling, a terminology glossary, and pilot translations (`web_enterprise`, `mrp_workorder`) as its first deliverables; modules changing in `043`/`048` are excluded from the first rollout.
- **`049` workcenter costing:** original Complete feature (not EE parity; `track: original` provenance) adding workcenter cost components (energy, depreciation, tooling, maintenance, labour, overhead, other), a Workcenter Cost Analysis report/menu, and live workcenter cost.
- **R1 remaining (`043`, `048`):** `043` delta specification in progress; `048` not started.
- **GİB live portal / SMMM:** owner decision of 2026-12-26 — no separate SMMM sign-off is required; GİB live portal acceptance still awaits an owner test account (consult the owner at that point).
- **AI/OCR policy:** all AI/OCR features use the owner's [`volkantasci/odoo-ai-gateway`](https://github.com/volkantasci/odoo-ai-gateway) service; missing AI/OCR capabilities are developed in that repository, not in `complete`.

---

Back to [README](../README.md) or [Roadmap](roadmap.md).
