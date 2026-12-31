# Odoo 20.0 EE Parity

_Assessment date: 2026-12-31 · Complete `origin/main` @ `248b4009` (code tip `a687da09`) · methodology and sources below_

Complete aims to cover the self-hostable, behaviour-level functionality of **Odoo 20.0 Enterprise** on Community Edition — and to lead where open, self-hosted or Türkiye-specific capability matters. This page records what "parity" means today, where Complete leads, where gaps remain, and how the next wave will close them. It is a public-source assessment, not a marketing checklist.

## Verdict

**Complete covers the self-hostable EE application surface broadly and leads in several dimensions, but "all Odoo 20.0 EE features are covered" is not yet a verified claim.**

- **Broadly covered:** all major self-hostable EE application domains have a Complete delivery — Accounting, Helpdesk, Planning/Field Service, Payroll, Sign, Documents, Knowledge, Studio, Subscriptions, Rental, Appointments (core), Marketing Automation, Social, WhatsApp, VoIP (softphone), Quality, PLM, Shop Floor, Barcode, MPS, Maintenance, ESG, Equity, Databases, and more. Track A-UX verified `40/40` slices (`730/730` scenarios); R1 refreshed `8/8` batches of the `20261223` EE delta for 85 modules.
- **Ahead / beyond EE:** open self-hostable AGPL stack (no subscription key or IAP credits), 22 original modules (`~15` genuinely beyond EE), the complete Türkiye statutory stack (`9/9` Nilvera parity + 8 statutory modules + statutory payroll + TCMB rates), self-hosted AI/OCR, `331` `tr.po` files covering the whole suite, `219/219` clean-room provenance, full-suite co-install CI over all 331 modules, and `109` OCA 20.0 ports. See [Where Complete leads](#where-complete-leads).
- **Not yet fully covered:** self-hostable gaps remain — Appointments sub-bridges, project/planning/timesheet holiday and subscription bridges, `account_online_payment`, general live currency rates, `data_merge`, `website_sign`, delivery/carrier connectors, CRM Enterprise extras, Website AI/importer, AI agentic parity (agents, MCP, voice, image generation), industry packages, and non-Türkiye EE localizations/payroll/EDI. See [Coverage matrix](#application-coverage-matrix) and [Gap register](#gap-register).
- **Out of scope by policy:** hosted infrastructure and paid IAP services (Odoo.sh/Odoo Online, bank-sync backend, hosted Phone Service/PBX, IAP credits, native mobile apps and push, IoT Box/hardware, marketplace/EDI/e-sign partner services) are not replicated. Some self-hosted alternatives exist (self-hosted AI gateway, softphone baseline, OFX/QIF import).

Two caveats matter for honest planning: R1 `8/8` is a **delta refresh**, not a full EE audit; and the EE repository is private, so the public EE module list is a **lower-bound** inventory. Public data may understate what EE ships. See [Method, evidence and limits](#method-evidence-and-limits).

## Where Complete leads

These are dimensions where Complete is ahead of, or structurally different from, what Odoo 20.0 EE offers — each backed by repository evidence:

| Dimension | Why it is ahead / beyond EE | Evidence |
|---|---|---|
| **Open, self-hosted stack** | 331 modules run on Community Edition with no EE subscription key and no IAP credit wall; all original addons are AGPL-3.0-only. EE is a paid shared-source subscription with paid IAP credits (SMS, OCR, AI, phone, lead generation, etc.). | `README.md`, `addons/*/__manifest__.py`, [`provenance/README.md`](../provenance/README.md) |
| **Türkiye statutory depth** | `9/9` Nilvera e-Fatura/e-Arşiv/e-İrsaliye parity, 8 statutory reasoning modules (MSUGT statements, year-end closing, legal books, e-Beyanname XML, e-Defter XBRL-GL, TCMB rates, revaluation, cheques), and Turkish statutory payroll (5510 SGK, 193 GVK, Law 7566, MUHSGK). Publicly identified EE Turkish modules cover reports, payroll and live rates; Complete extends well beyond that identified set (GİB live-portal acceptance is pending an owner test account). | `addons/complete_l10n_tr_*`, `upstream/l10n_tr_nilvera*`, [SMMM checklist](modules/l10n_tr/smmm_review_checklist.md) |
| **Self-hosted AI & OCR** | 11 original modules: self-hosted gateway client, OCR core and four OCR bridges, plus five domain copilots. No IAP credits; the gateway runs on owner infrastructure. EE 20.0 makes AI IAP-only and routes calls through Odoo's gateway. Complete is ahead on ownership and cost, but not on agentic breadth (see gaps). | `addons/complete_ai_gateway`, `complete_ocr`, `complete_*_ocr`, `complete_*_ai`; [AI guide](modules/ai/complete_ai_gateway.md), [OCR guide](modules/ai/complete_ocr.md) |
| **Original modules beyond EE** | `22` `track: original` modules; about 15 are genuinely beyond EE: workcenter costing, purchase accrual accounting, analytic budgets with PO commitments, account follow-up with TR mutabakat PDF, finance dashboards, MRP Gantt, clean Apps Store, self-hosted AI/OCR cluster. EE has no equivalent module for most of these. | `provenance/*.yaml` (`track: original`), [Workcenter Costing](modules/operations/workcenter_costing.md), [Purchase Accountant](modules/accounting/purchase_accountant.md), [Account Budget](modules/accounting/account_budget.md) |
| **Full Turkish interface** | `331` `tr.po` files (219 addons + 109 OCA + 3 upstream), inventory 328/328, missing 0, including Complete's own clean-room and OCA modules. Translations are AI-authored; native-speaker/owner review is pending. | `find . -name tr.po`, [i18n Rollout](modules/i18n-rollout.md) |
| **Clean-room auditability** | Every original module has an individual provenance record (`219/219`), line-overlap gates (`ratio <= 0.05`, `longest_run < 5`), an isolation model, verifier sessions and audit hashes. This is not an EE feature, but it is a delivery differentiator for regulated or audit-sensitive adopters. | [`provenance/README.md`](../provenance/README.md), [Process](process.md), [Isolation](isolation.md) |
| **Full-suite co-install CI** | Every push co-installs all 331 modules + `l10n_tr` in one database across 6 CI shards; `make gate` runs 781 tests plus static gates. Odoo's own CI does not co-install 331 third-party/clean-room modules together. | [Project Status](status.md), `.github/workflows/ci.yml` |
| **OCA ecosystem** | `109` OCA 20.0 ports add community capabilities EE does not ship or that Complete uses as foundations (MIS Builder, financial reports, asset management, credit control, multi-level MRP, DMS, field service, commissions, reporting). These are not EE equivalents, but they widen functional coverage. | [`oca/SOURCES.md`](../oca/SOURCES.md) |

**Caveat:** "ahead" is dimension-specific. EE still leads in the sheer breadth of enterprise features (AI agents/MCP/voice/image generation, ~169 evidenced localization modules, 20+ industry packages, hosted bank sync, native mobile, marketplace and carrier connectors, qualified e-signature and EDI services).

## Method, evidence and limits

**Public EE sources (accessed 2026-12-31):**

- [Odoo 20 release notes](https://www.odoo.com/odoo-20-release-notes) — 687 release-note items; an independent evidence-backed classification splits them into 341 Community / 90 partly / 256 Enterprise-only.
- [Odoo editions comparison](https://www.odoo.com/page/editions), [pricing](https://www.odoo.com/pricing), [Odoo 20.0 documentation](https://www.odoo.com/documentation/20.0/), [documentation repo branch 20.0](https://github.com/odoo/documentation/tree/20.0).
- [Public `odoo/odoo` 20.0 addons](https://github.com/odoo/odoo/tree/20.0/addons) — 659 CE addon directories as the negative control; [PR #281446](https://github.com/odoo/odoo/pull/281446) for Nilvera modules moving to EE.
- [Odoo IAP catalogue](https://iap.odoo.com/iap/all-in-app-services) — 19 listed in-app services; [Odoo Apps Store](https://apps.odoo.com/apps/modules/browse?series=20.0).
- Independent secondary analyses: [OCA blog](https://www.odoo-community.org/blog/news-updates-1/odoo-20-what-is-actually-in-community-257) and the [public 20.0 CE release-notes classification](https://smaddlsoft.github.io/odoo-community-release-notes/v20/) (module-license evidence and item split).

**Internal evidence (checked against the Complete tree on 2026-12-31):** 331 co-installed modules, 219 provenance records, 331 `tr.po` files, 1,448 screenshots, docs and CI state at code tip `a687da09` (CI run `52955669541` 6/6 green). Module mapping is name/README-level; it is not a per-feature certification.

**Clean-room:** no Odoo Enterprise source was read for this page. All EE facts come from public documentation, release notes, the public CE repository, the IAP catalogue and public third-party analyses. Comparisons are behaviour-level.

**Limits:**

1. The EE repository is private. `284` distinct EE module names are a public **lower bound** (`258` with explicit public license evidence: `169` `l10n_*` + `89` non-localization; `26` weaker names). Features never mentioned in release notes or docs are invisible publicly. The true EE module count is higher.
2. R1 `8/8` refreshed 85 already-delivered modules for EE changes between builds `20261106` and `20261223`; it is not a full EE parity audit. R1 provenance refresh is deferred.
3. Edition gating inside CE apps can be dynamic/licence-based; the editions page and docs are the best public truth, and a few items are medium confidence.
4. Module counts are not feature counts: `addons/` includes 128 auto-install bridges and 2 test modules; OCA ports are community modules, not EE equivalents.
5. Hosted/IAP components (bank-sync backend, AI gateway internals, Odoo push, Odoo.sh) are not publicly inspectable and are outside the parity target by project policy.

## Application coverage matrix

**Legend:** **Covered** = self-hostable EE capability has a Complete counterpart with documented evidence; **Partial** = core delivered, specific EE bridges/features missing (alternative via OCA/original noted); **Gap** = self-hostable EE capability with no current counterpart; **Out of scope** = hosted/IAP/hardware/native/marketplace/partner service, not replicated by policy; **Beyond EE** = Complete capability not offered by EE or broader than the identified EE module.

| Domain | Odoo 20.0 EE (public evidence) | Complete delivery (evidence) | Status |
|---|---|---|---|
| **Enterprise shell, mobile bridge, views** | `web_enterprise`, `web_mobile`, `web_gantt`, `web_map`, `web_grid`, `web_cohort` | `web_enterprise`, `web_mobile`, `hr_mobile`, `pos_hr_mobile`, `web_gantt` (+ Event/HR Gantts), `web_map`, `web_grid`, `web_cohort` | **Covered** |
| **Studio / no-code** | `web_studio`, `website_studio` | `web_studio` (R1 + issue #2 fixes), `website_studio`, original `complete_studio` | **Covered** |
| **Spreadsheets & dashboards** | `spreadsheet_edition`, `spreadsheet_dashboard_edition` | `spreadsheet_edition`, `spreadsheet_edition_account`, `spreadsheet_dashboard_edition`, `spreadsheet_dashboard_documents`, original finance dashboards | **Covered** |
| **Native mobile apps & push** | Android/iOS apps, `mail_mobile`, Odoo push service | Web mobile bridge only; no native app source or Odoo push service | **Out of scope** |
| **AI & agentic AI** | `ai`, `ai_agentic`, `ai_website`, `ai_website_sale`, `voip_ai`; ~50 `ai_*` modules (medium confidence); IAP credits only | `complete_ai_gateway`, `complete_ocr`, 4 OCR bridges, 5 copilots; agentic automation, MCP server, voice, image generation, AI fields not matched | **Partial** (self-hosted alternative) |
| **Accounting core** | `account_accountant`, `accountant`, `account_reports*`, `account_iso20022`, `account_inter_company_rules`, `account_fiscal_categories`, `account_transfer`, `analytic_enterprise`, `account_batch_payment`, `account_direct_debit`, `payment_sepa_direct_debit`, `account_3way_match` | Same clean-room modules + `complete_consolidation`, `account_intrastat`, `account_saft*`, `account_external_tax`, bank importers | **Covered** |
| **Assets & live currency rates** | `account_asset`, `currency_rate_live` | OCA `account_asset_management`; OCA `currency_rate_update` + TCMB via `complete_l10n_tr_rates` | **Partial** (alternative) |
| **Follow-up, budgets, purchase/MRP accountant** | `account_followup`, `account_budget` (weak public name), `purchase_accountant`, `mrp_accountant` | Original `complete_account_followup`, `complete_account_budget`, `complete_purchase_accountant`, `complete_mrp_accountant` | **Beyond EE** (original) |
| **Bank sync, online bill pay, loans, multi-country reports** | Bank synchronization (26,000+ banks, EE subscription + hosted aggregator); `account_online_payment`; loans; multi-country reports | OFX/QIF/CSV importers; open-banking abstraction is Wave F; `account_online_payment`, loans and multi-country reports deferred | **Out of scope / Gap** |
| **CRM Enterprise extras** | `crm_enterprise` (lead scoring/distribution), partner autocomplete/lead enrichment (IAP) | CE CRM only; no `crm_enterprise`; `complete_growth_ai` copilot is not a replacement | **Gap / Out of scope (IAP)** |
| **Sales, commissions, subscriptions, rental** | `sale_commission`, `sale_subscription`, `sale_renting`, `website_sale_renting`, `website_sale_subscription` | `partner_commission` + OCA commission modules; `sale_subscription`; `sale_renting`; `website_sale_renting`, `website_sale_subscription` | **Covered** (alternative for commissions) |
| **POS & displays** | `pos_enterprise`, `pos_restaurant_preparation_display`, `pos_order_tracking_display`, `pos_self_order_preparation_display`, `pos_online_payment_self_order_preparation_display`, `pos_enterprise_sms_whatsapp`, `whatsapp_pos_self_order`, `pos_urban_piper`, POS IoT | `pos_*` app/displays and `pos_settle_due`; `whatsapp_pos_self_order` and `pos_urban_piper` missing; POS IoT/hardware out of scope | **Covered / Partial** |
| **Marketplace connectors** | Amazon, Shopee, Lazada, TikTok, Shopify connectors (partner APIs; names partly weak) | No marketplace connectors; `sale_amazon` has no counterpart and is not offered | **Gap** (partner service) |
| **Project, planning, field service** | `project_enterprise`, `project_forecast`, `project_holidays`, `project_sale_subscription`, `sale_planning`, `sale_project_forecast`, `planning`, `planning_holidays`, `planning_field_service*` | `project_enterprise*`, `project_forecast`, `project_timesheet_forecast`, `sale_project_enterprise`, `sale_project_forecast`, `sale_planning`, `planning`, 7 `planning_field_service*`; holiday and subscription bridges missing | **Covered / Partial** |
| **Timesheets & timer** | `timesheet_grid`, `timesheet_grid_holidays`, `sale_timesheet_enterprise`, `timer` | `timesheet_grid`, `sale_timesheet_enterprise`, `timer`; `timesheet_grid_holidays` missing | **Covered / Partial** |
| **Appointments** | `appointment`, `website_appointment*`, `appointment_crm`, `appointment_account_payment`, `appointment_hr_recruitment` | `appointment` core only | **Partial** |
| **Helpdesk & website helpdesk** | `helpdesk`, `website_helpdesk*`, `helpdesk_mail_plugin` | `helpdesk` + 10 bridges + 7 `website_helpdesk*` modules | **Covered** |
| **Approvals, appraisals, referrals, HR Sign, Frontdesk** | `approvals`, `hr_appraisal*`, `hr_referral`, `hr_sign`, `frontdesk` | `approvals*`, `hr_appraisal*`, `hr_referral`, `hr_sign`, `frontdesk` | **Covered** |
| **Payroll & localizations** | `hr_payroll*`; payroll localizations for 14 countries (public docs) | `hr_payroll*`, `hr_contract_salary` + Turkish statutory payroll; non-Türkiye payroll localizations missing | **Covered (TR) / Gap (non-TR)** |
| **Marketing Automation, Social, WhatsApp** | `marketing_automation`, `social*`, `social_facebook`, `social_instagram`, `whatsapp*` | `marketing_automation`, `social`, `event_social`, `social_push_notifications`, `whatsapp`, `whatsapp_sign`; live social OAuth/connectors are Wave F, social ships sandbox/demo modes | **Covered / Partial** |
| **Events & surveys** | `event_enterprise`, `event_social` | `event_enterprise`, `event_social`, `event_track_gantt` | **Covered** |
| **MRP, MPS, Shop Floor, PLM, Quality, Maintenance, Barcode, Stock Enterprise** | `mrp_workorder`, `mrp_plm`, `mrp_mps`, `quality_control`, `quality_mrp`, `maintenance_enterprise`, `mrp_maintenance`, `stock_barcode*`, `stock_enterprise` | All delivered clean-room (+ original `complete_mrp_gantt`, `complete_workcenter_costing`); R1 046 refreshed barcode/MRP/quality | **Covered / Beyond EE** |
| **Delivery / carrier connectors** | `delivery_sendcloud` and DHL/FedEx/UPS-style carrier connectors (names partly weak) | No carrier connector modules identified (OCA `delivery_state` etc. are not equivalents) | **Gap** |
| **IoT, RFID, electronic shelf labels** | `iot` family, IoT Box, Windows virtual IoT, RFID, ESL | None; hardware/IoT waits for a real device list | **Out of scope / pending** |
| **Documents, Sign, Knowledge** | `documents` + bridges, `sign`, `hr_sign`, `website_sign`, `knowledge`; qualified e-signature via itsme/emSigner IAP | `documents` + 19 bridges; `sign`, `hr_sign`, `hr_recruitment_sign`, `documents_sign`; `knowledge`, `website_knowledge`; `website_sign` and qualified e-signature missing | **Covered / Gap** |
| **Data cleaning, data merge, worksheet, room** | `data_cleaning`, `data_merge`, `worksheet`, `room` | `data_cleaning`, `worksheet`, `room`; `data_merge` missing | **Covered / Gap** |
| **Website AI, importer, SEO AI** | `ai_website`, `ai_website_sale`, website importer/scraper (EE subscription) | Self-hosted copilots only; no website-specific AI assistant or importer | **Gap / Partial** |
| **ESG, Equity, Databases** | `esg`, `equity`, `databases`, `databases_auth` | `esg`, `esg_hr`, `esg_hr_fleet`, `equity`, `databases`, `databases_auth`; ESG catalogs are offline-only | **Covered / Partial** |
| **Compliance: Intrastat, SAF-T, imports, external tax, UNSPSC** | `account_intrastat`, `account_saft*`, `account_external_tax`, `product_unspsc`, import tools | `account_intrastat`, `account_saft`, `account_saft_import`, `account_base_import`, OFX/QIF importers, `account_external_tax`, `product_unspsc` | **Covered** |
| **Industry packages** | 20+ EE-only industry packages in 20.0; 116 industry docs pages (accounting firm, hospitality, property, healthcare, etc.) | None; configuration bundles not built | **Gap** |
| **Türkiye localization** | `l10n_tr` CE base + `l10n_tr_reports`, Turkish payroll modules, `l10n_tr_currency_live_rate`, Nilvera e-invoice/e-dispatch (EE in 20.0) | `complete_l10n_tr_*` (8 statutory) + statutory payroll + TCMB rates + `9/9` Nilvera parity (`upstream/` + clean-room bridges); GİB live acceptance pending | **Covered / Beyond EE** |
| **Other localizations & EDI** | 169 evidenced `l10n_*` EE modules (reports, payroll, EDI, SAF-T), 50 localization docs, 14 payroll localizations | Only Türkiye complete; no other EE localization modules; Wave G tiers 347 non-TR localizations by demand | **Gap** |
| **Hosted platform & services** | Odoo Online, Odoo.sh, upgrades, support, IAP credits, e-sign/EDI/AML partner services | Self-hosted Docker/Podman compose stack; no hosted platform; no IAP | **Out of scope** |

## Gap register

Ordered by how directly a gap affects the "cover all EE features" goal. Every item must be validated against the public EE feature list before implementation; public evidence can be incomplete.

| # | Gap | Type | Suggested next step |
|---|---|---|---|
| G-01 | **R1 parity is delta-verified only**: `8/8` covers 85 modules between `20261106`→`20261223`; R1 gaps in `043`, `048`, `047`, `044`, `045` and deferred R1 provenance refresh | Verification / quality | Schedule R1 provenance refresh and close or explicitly waive each known R1 gap (see [Roadmap](roadmap.md)) |
| G-02 | **Services bridge gaps**: `website_appointment*`, `appointment_crm`, `appointment_account_payment`, `appointment_hr_recruitment`, `project_holidays`, `timesheet_grid_holidays`, `planning_holidays`, `project_sale_subscription`, `website_sale_renting_planning` | Self-hostable gap | Bundle as a small "services bridges" workstream (glue-only modules, high value/low risk) |
| G-03 | **Accounting gaps**: `account_online_payment`, general live currency rates beyond TR, multi-ledger consolidation verification, `account_asset` parity check | Self-hostable gap | Verify asset parity; add provider-based live rates; scope `account_online_payment`; decide bank-sync/open-banking approach in Wave F |
| G-04 | **Productivity gaps**: `data_merge`, `website_sign`, website AI assistant/importer, AI agentic features (agents/MCP/voice/image generation) | Self-hostable gap | Quick wins for `data_merge`/`website_sign`; run a scoped AI-agentic parity spike on the self-hosted gateway |
| G-05 | **Delivery & marketplace connectors**: delivery carriers (Sendcloud/DHL/FedEx/UPS), Amazon/Shopee/Lazada/TikTok/Shopify | Partner-service / self-hostable | Decide boundary: build OSS generic connector framework (Wave F) vs mark partner services out of scope |
| G-06 | **CRM Enterprise extras**: lead scoring/distribution, partner autocomplete/enrichment (IAP) | Self-hostable / IAP | Decide whether to implement self-hosted lead scoring/enrichment with the AI gateway; mark IAP parts out of scope |
| G-07 | **Non-Türkiye localizations, payroll localizations, EDI, SAF-T** | Self-hostable gap, large effort | Tier by demand (Wave G); pick the next 1–2 countries with public-law specs and partners; never derive from EE source |
| G-08 | **Industry packages (20+ EE-only verticals)** | Configuration bundles | Evaluate demand; build original configuration bundles over existing Complete/OCA modules (no EE content) |
| G-09 | **AI agentic breadth** | Self-hostable alternative | Extend `odoo-ai-gateway` + `complete_ai_gateway` with MCP support, scheduled agents, AI fields; compare feature-by-feature with public EE AI docs |
| G-10 | **Out-of-scope confirmations**: bank sync backend, hosted Phone Service/PBX, native mobile apps/push, IoT hardware, qualified e-signature/EDI certification, hosted platform | Out of scope | Record explicit decisions in the roadmap so "not done" is intentional, not accidental |
| G-11 | **Other hygiene**: 4 Gantt modules lack README; `sale_amazon` no counterpart; deferred `om_file_preview`, GİB live acceptance, gateway deployment, AI-authored i18n review pending | Quality / operations | Track in the normal maintenance queue; fix cheap items early |

## Next wave: EE 20.0 parity closure

Recommended sequence — first make the baseline verifiable, then close high-value self-hostable gaps, then take owner decisions on the big-ticket items, while keeping the beyond-EE lead:

1. **P0 — Verified parity baseline (start now).** Freeze this page as the dated public EE baseline; add a per-app scorecard (`Covered` requires acceptance evidence, not just a module name); record explicit out-of-scope decisions; refresh after every wave. Add a short "EE parity delta" line to each delivery-wave entry in [Delivery History](delivery-history.md).
2. **P1 — Close high-impact self-hostable gaps (next wave).** Start with G-02 (services bridges), G-04 quick wins (`data_merge`, `website_sign`), G-03 verification items (`account_asset`, live currency rates, multi-ledger consolidation), and the Website AI/importer evaluation. These are mostly glue or modest modules with direct feature-visibility gains.
3. **P2 — Owner decisions and scoping (parallel).** Decide the boundary for G-05 (carriers/marketplaces), G-06 (CRM extras), G-08 (industry packages), G-07 (non-TR localizations priority), and G-10 (hosted/native/hardware out-of-scope list). Then scope the chosen items as a dedicated wave; do not start large localisation/industry work without demand evidence.
4. **P3 — Extend the beyond-EE lead.** Keep investing in the differentiators: Turkish statutory depth and GİB live acceptance (owner test account), gateway deployment and self-hosted AI/OCR, original accounting/workcenter modules, native review of Turkish translations, R1 provenance refresh, Wave E5b–E8 and Wave F–G (open connectors, tier-1 localizations), performance and security.

**Suggested success metrics for the next wave:** verified app-level coverage (% of public EE apps with acceptance evidence), number of self-hostable gaps closed, number of explicit out-of-scope decisions, green full-suite CI on every push, `make gate` + test totals, i18n/missing count, provenance refresh state, and open GitHub issue closure time. Re-run this assessment at the end of each wave and keep the date and commit in the header.

## Sources

- Odoo 20 release notes: <https://www.odoo.com/odoo-20-release-notes>
- Odoo editions comparison: <https://www.odoo.com/page/editions> · Pricing: <https://www.odoo.com/pricing>
- Odoo 20.0 documentation: <https://www.odoo.com/documentation/20.0/> · docs repo: <https://github.com/odoo/documentation/tree/20.0>
- Public Odoo 20.0 CE addons: <https://github.com/odoo/odoo/tree/20.0/addons> · Nilvera PR: <https://github.com/odoo/odoo/pull/281446>
- Odoo IAP catalogue: <https://iap.odoo.com/iap/all-in-app-services> · Odoo Apps Store: <https://apps.odoo.com/apps/modules/browse?series=20.0>
- Independent secondary sources: <https://www.odoo-community.org/blog/news-updates-1/odoo-20-what-is-actually-in-community-257>, <https://smaddlsoft.github.io/odoo-community-release-notes/v20/>

Internal evidence links: [Project Status](status.md), [Delivery History](delivery-history.md), [Roadmap](roadmap.md), [Screenshots](screenshots.md), [Provenance](../provenance/README.md), [OCA Sources](../oca/SOURCES.md).

---

Back to the [README](../README.md) · [Roadmap](roadmap.md) · [Documentation Index](README.md).
