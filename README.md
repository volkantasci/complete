<div align="center">

# Complete

**Free, clean-room, AGPL-3.0 Enterprise-grade modules for Odoo 20.0 Community Edition**

[![CI](https://github.com/volkantasci/complete/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/volkantasci/complete/actions/workflows/ci.yml)
[![License: AGPL-3.0-only](https://img.shields.io/badge/License-AGPL--3.0--only-blue.svg)](LICENSE)
[![Odoo 20.0 CE](https://img.shields.io/badge/Odoo-20.0%20Community-714B67.svg)](docker/versions.env)
[![Modules](https://img.shields.io/badge/Co--Installed%20Modules-352-2ea44f.svg)](docs/status.md)
[![Provenance](https://img.shields.io/badge/Clean--Room%20Provenance-240%2F240-017E84.svg)](provenance/README.md)
[![Track A-UX](https://img.shields.io/badge/Track%20A--UX%20Parity-40%2F40%20Slices%20%C2%B7%20730%2F730%20Scenarios-success.svg)](docs/delivery-history.md)
[![R1 EE Refresh](https://img.shields.io/badge/R1%20EE%20Refresh-8%2F8%20Batches%20Delivered-007EC6.svg)](docs/roadmap.md)
[![EE Parity Scorecard](https://img.shields.io/badge/EE%20Parity%20Scorecard-v1%20%C2%B7%2041%20Apps-017E84.svg)](docs/ee-parity-scorecard.md)
[![Turkish i18n](https://img.shields.io/badge/T%C3%BCrk%C3%A7e%20i18n-T%C3%BCm%20Mod%C3%BCller%20%C3%87evrildi-2ea44f.svg)](docs/modules/i18n-rollout.md)

[Why Complete](#why-complete) · [Status](#status-at-a-glance) · [EE 20.0 Parity](#odoo-200-ee-parity) · [Product Suites](#product-suites) · [Screenshots](#screenshots) · [Roadmap](#roadmap) · [Quick Start](#quick-start) · [Documentation](#documentation)

</div>

---

**Complete** rebuilds the functionality, visual polish, and daily workflows of Odoo Enterprise as free, open-source modules for **Odoo 20.0 Community Edition** — complemented by Odoo 20.0 ports of [OCA](oca/SOURCES.md) modules, preserved LGPL-3 upstream connectors, self-hosted AI & OCR through the separate [`volkantasci/odoo-ai-gateway`](https://github.com/volkantasci/odoo-ai-gateway) service, and full Türkiye statutory accounting & payroll compliance.

The repository currently ships **352 co-installed modules** (`240` clean-room/statutory `addons/` + `109` OCA ports + `3` upstream), **240/240** clean-room provenance records, **1,448** curated screenshots across `138` module asset folders, and a complete Turkish interface — all exercised together on every push.

---

## Why Complete

- **100% clean-room & auditable.** Zero Odoo Enterprise source code. Every original module in `addons/` is built from clean-room behavioural specifications or public regulations, tracked with an individual [provenance record](provenance/README.md) (`240/240`), and automatically checked for line overlap (`ratio <= 0.05`, `longest_run < 5`). R1-refreshed modules keep their original verified records until the wave-end provenance refresh.
- **Broad Odoo 20.0 Enterprise parity — and beyond.** Visual and UX parity is verified across desktop light, desktop dark and mobile touch (`390×844`, `0px` horizontal overflow) with Material Symbols iconography and zero vendor upsells, IAP credit walls or upgrade banners. Track A-UX covers `40/40` slices and `730/730` acceptance scenarios; all `8/8` R1 EE parity refresh batches are delivered. Complete goes further with 22 original modules (plus 21 public-doc-derived EE-1/EE-2 parity modules on the original track), a complete Türkiye statutory stack, self-hosted AI/OCR, `109` OCA 20.0 ports and full Turkish localization.
- **Full-suite co-install verified.** All **`352` modules** + `l10n_tr` install and run together, verified on every push across **6 parallel GitHub Actions CI shards**. `make gate` runs **781** tests plus static gates (headers, manifests, sources, provenance, docs links, test inventory).
- **Türkiye statutory compliance, end to end.** 9/9 Nilvera e-Fatura/e-Arşiv/e-İrsaliye parity, MSUGT statements, legal books, TCMB EVDS FX rates, inflation/FX revaluation, cheques, e-Beyanname XML (GİB v134.0), e-Defter XBRL-GL, and Turkish statutory payroll (5510 SGK, 193 GVK, Law 7566, MUHSGK).
- **AI & OCR, self-hosted.** All AI/OCR capabilities run through the owner's [`odoo-ai-gateway`](https://github.com/volkantasci/odoo-ai-gateway) service; Complete ships the Odoo-side integration modules (`complete_ai_gateway`, `complete_ocr`, domain copilots and OCR bridges). The gateway defaults to OpenRouter with DeepSeek V4.1 Flash 1214; image generation is deprioritized/disabled.
- **Complete Turkish interface.** `352` `tr.po` files cover all 349 addons+OCA modules (T0/T1/T2/excluded: missing `0`), including the 8 EE-1 and 13 EE-2 new modules. Translations are AI-authored; native-speaker/owner spot review is pending.

---

## Status at a glance

_As of 2026-12-31 · code tip `f5a95e54` · CI run `52993505240` 6/6 green_

| Area | Current state |
|---|---|
| **Co-installed modules** | **352** (`240` `addons/` + `109` `oca/` + `3` `upstream/`) |
| **Clean-room provenance** | **240/240** (`189` clean-room: 177 explicit + 12 default, `43` original, `8` regulatory) |
| **EE parity waves** | Track A-UX **40/40 slices · 730/730 scenarios**; R1 EE refresh **8/8 batches** delivered with per-batch gaps documented; **EE-1 P0 Verified Scorecard v1** published (41 rows); **EE-2 batch 2 + AI P1** delivered (13 modules) |
| **EE parity baseline** | **Verified Scorecard v1**: 41 rows — 22 Covered (core), 2 Covered (alternative), 6 Partial, 6 Gap, 1 Decision pending, 2 Out of scope, 2 Beyond EE; EE-1/EE-2 deltas appended; rubric, owner decisions (2027-01-02) and next actions in [Verified Scorecard v1](docs/ee-parity-scorecard.md) |
| **Turkish localization** | **352 `tr.po`** files; inventory **349/349**, missing **0** |
| **Quality gates** | `make gate`: **781** tests + all static gates; latest suites: EE-2 AI modules **59**, bridges/web-data **68**, appointment **44**; EE-1 **62** + **47**; earlier `/stock_barcode` + `/stock_barcode_mrp` 41, `/web_studio` 32 + Hoot 28, `/documents` 25 |
| **CI** | **EE-2 6/6 GREEN** for code tip `68516291` (run `53290826260`: all six jobs; earlier runs `53279087084` and `53286270162` failed erp-modules/web-shell on four date-rollover and two integration/pixel tests, fixed test-only in `b3334687` and `68516291`); **EE-1 wave 6/6 GREEN** for code tip `f5a95e54` (run `52993505240`: all six jobs) |
| **Screenshots** | **1,448** PNG captures in `138` module asset folders |
| **GitHub issues** | `#3`, `#4`, `#5` closed; `#1`, `#2` fixed and pushed, open for reporter confirmation; `#6`, `#7` awaiting reporter/owner replies |

Full metrics, latest wave details, CI ledger and issue notes live in **[Project Status](docs/status.md)**. For the chronological ledger see **[Delivery History](docs/delivery-history.md)**; for plans see **[Roadmap](docs/roadmap.md)**.

---

## Odoo 20.0 EE parity

Complete targets functional, visual and workflow parity with Odoo 20.0 Enterprise on Community Edition — and deliberately exceeds it where open, self-hosted or Türkiye-specific capability matters.

A dated, public-source assessment — coverage matrix, gap register and next-wave plan — is in **[EE 20.0 Parity](docs/ee-parity.md)**; per-app evidence, evidence tiers and the decision register are in **[Verified Scorecard v1](docs/ee-parity-scorecard.md)**. In short: broad coverage of self-hostable EE apps and clear leads in several dimensions, but not yet a verified "all EE features" claim. The AI gateway profile is OpenRouter with DeepSeek V4.1 Flash 1214 (owner decision 2027-01-02).

- **Delivered parity:** Track A-UX `40/40` slices (`730/730` scenarios), all `8/8` R1 EE refresh batches against the `20261223` reference build, `17` EE app names provided as Complete apps, and Türkiye `l10n_tr` parity at `9/9`. EE-1 batch 1 (2026-12-31) adds the appointment bridges (`website_appointment`, `appointment_crm`, `appointment_hr_recruitment`), the Data Merge module surface (`data_merge` + crm/helpdesk/project/utm bridges) and multi-ledger accounting fixes (CE 20.0 ledger semantics, active Consolidation submenu, ledger filter test). EE-2 batch 2 (2027-01-02) adds AI fields, MCP server, SEO Fill with AI, transcription, appointment payment/CRM bridges, project/timesheet/planning holiday bridges, subscription/rental planning bridges, `website_sign` and `data_merge_stock_account`; the AI gateway defaults to OpenRouter with DeepSeek V4.1 Flash 1214.
- **Beyond EE:** 22 original modules (workcenter costing, purchase accrual accounting, account follow-up, analytic budgets, bank-statement OCR, finance dashboards), plus 21 public-doc-derived EE-1/EE-2 parity modules on the original track, the complete Türkiye statutory stack, self-hosted AI/OCR, `109` OCA 20.0 ports, full Turkish localization, and full-suite co-install CI.
- **Not yet full parity:** AI agentic breadth (agents/skills/triggers, conversation store; image generation deprioritized), website-level AI assistant and site importer, delivery/carrier connectors, CRM Enterprise extras, industry packages, non-Türkiye localizations/payroll/EDI, R1 gaps and general live currency provider breadth remain gaps; `website_sign` and the holiday/subscription bridges are documented clean-room interpretations; `account_online_payment` is out of scope (hosted bank-sync bridge), not a self-hostable gap. See [EE 20.0 Parity](docs/ee-parity.md), [Verified Scorecard v1](docs/ee-parity-scorecard.md) and the EE-2 delta.
- **Explicit boundaries:** hosted services and paid IAP are not replicated (hosted VoIP Phone Service/PBX, online bank sync and `account_online_payment`, marketplace/IAP credits); AI image generation is deprioritized/disabled by default; VoIP ships its self-hosted softphone baseline; hardware/IoT waits for a real device list; GİB live-portal acceptance awaits an owner test account. R1 per-batch gaps (`043`, `048`) and deferred modules are recorded in the [Roadmap](docs/roadmap.md).

---

## Product Suites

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
| **Services & Field Service** | Project Enterprise Gantt & Resource Forecasting (`project_enterprise*`, `project_forecast`, `sale_planning`), Planning-Unified Field Service (`planning_field_service*` with Live Map, Haversine travel bars, custom Worksheets, Equipment & Stock), Timesheet Grid (`timesheet_grid`, `sale_timesheet_enterprise`), Shift Planning (`planning`), Appointment bridges (`website_appointment`, `appointment_crm`, `appointment_hr_recruitment`, `appointment_account_payment`, `website_appointment_crm`), Time-off bridges (`project_holidays`, `timesheet_grid_holidays`, `planning_holidays`), Subscription/rental planning bridges (`project_sale_subscription`, `website_sale_renting_planning`), Helpdesk & SLA (`helpdesk`, `website_helpdesk*`) | [Services](docs/modules/services/services.md) |
| **Productivity & Studio** | 3-Pane Drive Documents Hub (`documents` + 18 cross-app `documents_*` bridges), Knowledge Wiki (`knowledge`, `website_knowledge`), e-Signature (`sign`), Meeting Rooms & Tablet Kiosk (`room`), Data Cleaning & Data Merge (`data_cleaning`, `data_merge*`, `data_merge_stock_account`), e-Signature (`sign`, `website_sign`), Custom Worksheets (`worksheet`), Visual App/View/Report Builder (`web_studio`, `website_studio`) | [Productivity](docs/modules/productivity/productivity.md) · [Studio](docs/modules/studio/studio.md) |
| **Growth & Omnichannel** | Subscriptions (`sale_subscription*`), Rental (`sale_renting*`), Marketing Automation Flow Builder (`marketing_automation`), Appointments (`appointment`), Social Marketing (`social`, `event_social`), VoIP Softphone (`voip`), Reception Frontdesk (`frontdesk`), WhatsApp Business (`whatsapp*`) + 18 OCA Growth modules | [Growth](docs/modules/growth/growth.md) |
| **Point of Sale & Displays** | Preparation Display touchscreen board (`pos_enterprise`), Restaurant Kitchen Display (`pos_restaurant_preparation_display`), public Customer Order Tracking (`pos_order_tracking_display`), kiosk Self-Order paper alerts (`pos_self_order_preparation_display`), online-payment confirmation bridge (`pos_online_payment_self_order_preparation_display`), SMS/WhatsApp order notifications (`pos_enterprise_sms_whatsapp`), and Customer Settle Due (`pos_settle_due`) | [Preparation Display](addons/pos_enterprise/README.md) |
| **AI & OCR (via `odoo-ai-gateway`)** | All AI/OCR capabilities use [`volkantasci/odoo-ai-gateway`](https://github.com/volkantasci/odoo-ai-gateway); missing AI/OCR capabilities are developed there, not in `complete`. Complete ships the Odoo-side `complete_ai_gateway` (HMAC webhooks, chatter copilot, prompt templates, audit logs) and `complete_ocr` (vendor bills, expenses, recruitment CVs) plus domain copilots (`complete_{helpdesk,productivity,operations,growth,studio}_ai`); EE-2 adds AI Fields (`complete_ai_fields`), MCP Server (`complete_ai_mcp`), SEO Fill with AI (`complete_ai_website`) and transcription (`complete_ai_transcription`); gateway defaults to OpenRouter + DeepSeek V4.1 Flash 1214; image generation deprioritized | [AI Gateway](docs/modules/ai/complete_ai_gateway.md) · [OCR](docs/modules/ai/complete_ocr.md) |
| **Türkçe Arayüz (i18n)** | Turkish localization for Complete's own clean-room addons and OCA modules: **all tiers complete** — 352 `tr.po` files, 349/349 inventory modules (T0 18, T1 255, T2 18, excluded 58), missing 0; R3 translated the final 73 baseline modules / 5,975 source terms, EE-1 added 8 modules / 62 terms and EE-2 added 13 modules / 426 terms with `validate` OK and 100% source-extractor coverage (no Odoo POT for the newest modules). All translations are AI-authored and need native speaker / owner spot review | [i18n Rollout](docs/modules/i18n-rollout.md) · [Glossary](docs/modules/i18n-terms-tr.md) |

For the full phase-by-phase and slice-by-slice verification ledger, see [Delivery History](docs/delivery-history.md) and the [Roadmap](docs/roadmap.md).

---

## Screenshots

All screenshots are captured directly from Complete running on Odoo 20.0 Community Edition. A few highlights:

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

The full gallery — 1,448 captures across desktop light/dark, mobile and module flows — is in **[Screenshots](docs/screenshots.md)**.

---

## Roadmap

| Phase | Scope | Status |
|---|---|---|
| **Track A-UX parity** (`003`–`040`) | Visual/UX parity across 40 slices, desktop light/dark + mobile | **Done** — 40/40 slices, 730/730 scenarios |
| **R1 EE parity refresh** (`20261223`) | 85 addons modules with Enterprise changes, 8 batches (`041`–`048`) | **Done** — 8/8 batches; `043`/`048` known gaps recorded |
| **R2 — localization, original work, accounting close-out** | Turkish T0/T1, `049` workcenter costing, `050` purchase/MRP accountant, follow-up, budgets, bank OCR, dashboards | **Done** |
| **R3 — final Turkish wave** | Last 73 modules / 5,975 terms; 331 baseline `tr.po` files (352 now with EE-1/EE-2) | **Done** |
| **Issue-fix wave (2026-12-31)** | `#1` stock_barcode, `#2` web_studio (backend + frontend), `#3` image thumbnails | **Done** — pushed; CI green; reporters confirming |
| **EE 20.0 parity assessment (2026-12-31)** | Public EE inventory, coverage matrix, gap register and next-wave plan | **Published** — [EE 20.0 Parity](docs/ee-parity.md) |
| **EE-1 — P0 baseline + P1 batch 1 (2026-12-31)** | Verified Scorecard v1; appointment bridges (`website_appointment`, `appointment_crm`, `appointment_hr_recruitment`); Data Merge module surface (`data_merge` + crm/helpdesk/project/utm bridges); accounting ledger + Consolidation menu fixes; AI/accounting evaluations; tr.po for new modules | **Done** — pushed at `f5a95e54`; CI `52993505240` 6/6 green |
| **EE-2 — batch 2 + AI P1 (2027-01-02)** | AI fields, MCP server, SEO Fill with AI, transcription; appointment payment/CRM bridges; holiday and subscription/rental bridges; `website_sign`; Data Merge UI test + `data_merge_stock_account`; OpenRouter/DeepSeek V4.1 Flash 1214 gateway default; `tr.po` for 13 modules | **Done** — CI `53290826260` 6/6 GREEN (earlier runs fixed test-only in `b3334687`/`68516291`) |
| **Next: EE-2 push/CI + P2 & remaining gaps** | Push Complete + gateway; full CI; AI agentic P2 (agents/skills/triggers, conversation), site importer/page assistant, CRM extras, carriers/marketplaces, industries, non-TR localizations, R1 provenance refresh, GİB live acceptance | **Planned** — [Verified Scorecard v1](docs/ee-parity-scorecard.md) · [Roadmap](docs/roadmap.md) |
| **Wave E5b–E8** | Remaining cross-app integration bundles (Helpdesk, Omnichannel, POS, accounting dashboards) | **Planned** |
| **Wave F–G & continuous** | Open connectors (calendar, open banking, social, ESC/POS), tier-1 non-TR localizations, performance, security | **Planned** |

Detailed phase scope, per-batch parity evidence, known gaps and decisions: **[Roadmap](docs/roadmap.md)**.

---

## Repository Layout

```text
complete/
├── addons/         # 240 clean-room AGPL-3.0-only & statutory modules (189 clean-room, 43 original, 8 regulatory)
├── oca/            # 109 Odoo 20.0 ports of OCA modules (see oca/SOURCES.md)
├── upstream/       # 3 preserved LGPL-3 upstream modules (l10n_tr_nilvera*)
├── provenance/     # 240/240 per-module clean-room provenance YAML records
├── docker/         # Pinned Odoo 20.0 CE container & Postgres 17 compose stack
├── tools/          # Static gates (headers, manifests, sources, provenance, links, pytest)
└── docs/           # Status, roadmap, process, licensing, module guides & screenshots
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

## Documentation

Full navigation: **[Documentation Index](docs/README.md)**.

- **Start here:** [Project Status](docs/status.md) · [EE 20.0 Parity](docs/ee-parity.md) · [Verified Scorecard v1](docs/ee-parity-scorecard.md) · [Roadmap](docs/roadmap.md) · [Delivery History](docs/delivery-history.md) · [Screenshots](docs/screenshots.md)
- **Product guides:** [Platform](docs/modules/platform/platform_views.md) · [Accounting](docs/modules/accounting.md) · [Türkiye Statutory](docs/modules/l10n_tr/smmm_review_checklist.md) · [People](docs/modules/people/people.md) · [Operations](docs/modules/operations/operations.md) · [Services](docs/modules/services/services.md) · [Productivity](docs/modules/productivity/productivity.md) · [Studio](docs/modules/studio/studio.md) · [Growth](docs/modules/growth/growth.md) · [AI/OCR](docs/modules/ai/complete_ai_gateway.md)
- **Engineering & governance:** [Clean-Room Process](docs/process.md) · [Isolation Model](docs/isolation.md) · [Module Authoring](docs/module-authoring.md) · [Licensing](docs/licensing.md) · [OCA Porting](docs/oca-porting.md) · [Slice Runbook](docs/slice-runbook.md) · [Provenance Ledger](provenance/README.md)
- **Community:** [Contributing](CONTRIBUTING.md) · [Code of Conduct](CODE_OF_CONDUCT.md) · [Security Policy](SECURITY.md)

---

## License & Trademark

Complete is licensed under the **GNU Affero General Public License, version 3 only (`AGPL-3.0-only`)** — see [LICENSE](LICENSE). Ported OCA modules in `oca/` and upstream modules in `upstream/` retain their upstream `AGPL-3.0` or `LGPL-3.0` licences (tracked in [oca/SOURCES.md](oca/SOURCES.md)). Files in `docker/` derive from the official Odoo Docker recipe under `LGPL-3.0`; see [docker/NOTICE.md](docker/NOTICE.md).

Odoo is a trademark of Odoo S.A. Complete is an independent open-source project and is not affiliated with or endorsed by Odoo S.A.
