# Complete

Complete rebuilds the functionality and the look of Odoo Enterprise features as free modules for Odoo Community Edition, complemented by Odoo 20.0 ports of OCA modules (`oca/`), preserved LGPL-3 upstream modules (`upstream/`), and original statutory modules built from public regulations (`addons/`). Every original module is licensed AGPL-3.0-only (ported OCA and upstream modules keep their upstream AGPL-3.0 or LGPL-3.0 licence), targets the latest Odoo release line (currently 20.0), and ships with tests, documentation, and Complete's own screenshots.

Complete contains no Odoo Enterprise code; every module comes from a clean-room behavioural spec, an upstream OCA repository, or public regulations and standards.

Read the [process description](docs/process.md) to see how that works, the [licensing notes](docs/licensing.md) for what may and may not enter the repository, and [CONTRIBUTING.md](CONTRIBUTING.md) before sending a change.

## Status

| Phase | Content | Status |
|---|---|---|
| 0 — Foundation | Repositories, policy and process docs, isolation layers, tools, Odoo image, CI | Done |
| Pilot | One small slice end to end (`timer`) | Done |
| Gateway admin UI | Administration UI for the AI and OCR gateway | Built; deployment pending |
| 1 — Platform | Web shell, theme & dark mode, mobile bridge, Gantt views (Events, Attendances, Time Off), Grid (`complete_web_grid`), Cohort (`complete_web_cohort`), Map (`complete_web_map`), Interactive Spreadsheets (`complete_spreadsheet`) | Done: web shell, dark-mode theme, mobile bridge, Gantt views (with dependencies, drag/resize, Events/Attendances/Time Off), plus editable Grid, Cohort, Map, and interactive `o-spreadsheet` editor co-installed and tested on Odoo 20 Community ([Platform views guide](docs/modules/platform/platform_views.md)) |
| 2 — AI and OCR | Gateway OLG & OCR extensions (`odoo-ai-gateway`), `complete_ai_gateway`, `complete_ocr`, `complete_account_ocr`, `complete_hr_expense_ocr`, `complete_hr_recruitment_ocr` | Done: self-hosted AI gateway client (HMAC async webhooks, OLG chat, prompt templates, chatter assistant, audit logs) and document OCR for vendor bills/invoices, expenses, and recruitment CVs ([AI Gateway](docs/modules/ai/complete_ai_gateway.md), [OCR suite](docs/modules/ai/complete_ocr.md)) |
| 3 — Finance & Türkiye | 25 OCA 20.0 accounting modules (`oca/`) + 3 LGPL-3 upstream Nilvera e-Fatura/e-Arşiv/e-İrsaliye modules (`upstream/`) + 8 Türkiye statutory modules (`complete_l10n_tr_*`: statements, closing, books, TCMB rates, revaluation, cheques, e-Beyanname declarations, e-Defter XBRL-GL) | Built & annual integration tested: 25 OCA modules (100 % Turkish), 3 Nilvera e-document modules (48/48 tests), and all Türkiye statutory modules verified end-to-end across a full 12-month fiscal year with offline GİB v134.0 & e-Defter XSD/Schematron validation; awaits certified accountant sign-off ([accounting guide](docs/modules/accounting.md), [SMMM checklist](docs/modules/l10n_tr/smmm_review_checklist.md)) |
| 4 — Services | 23 OCA 20.0 Services modules (Helpdesk + SLA + Portal + Rating + Merge, Field Service + Stock/Account/Timesheet/Calendar, Project & Timesheet extensions) + `complete_helpdesk_ai`, `complete_project_gantt`, `complete_planning` | Done: 26 Services modules co-installed and tested on Odoo 20 Community ([Services guide](docs/modules/services/services.md)) |
| 5 — Productivity | 16 OCA 20.0 Documents & Knowledge modules (`dms*`, `document_knowledge`, `document_page*`, `document_url`, `attachment_zipped_download`) + `complete_sign`, `complete_room`, `complete_productivity_ai` | Done: 19 Productivity modules co-installed and tested on Odoo 20 Community including DMS browser tours ([Productivity guide](docs/modules/productivity/productivity.md)) |
| 6 — Operations | 33 OCA 20.0 Operations modules (MRP/MPS `mrp_multi_level*`, Quality `quality_control*_oca`, Preventive Maintenance `maintenance_plan*`, Warehouse/WMS & Multi-Barcode) + `complete_mrp_gantt`, `complete_plm`, `complete_operations_ai` | Done: 36 Operations modules co-installed and tested on Odoo 20 Community ([Operations guide](docs/modules/operations/operations.md)) |
| 7 — People | 9 OCA 20.0 HR & Payroll modules (`payroll`, `payroll_account`, `hr_department_code`, `hr_employee_age`, `hr_employee_document`, `hr_employee_relative`, `hr_course`, `hr_employee_medical_examination`, `hr_job_category`) + `complete_approvals`, `complete_appraisal`, `complete_l10n_tr_payroll` | Done: 12 People & Türkiye Bordro modules co-installed and tested on Odoo 20 Community, including end-to-end MUHSGK GİB XSD validation ([People guide](docs/modules/people/people.md)) |
| 8 — Growth | 18 OCA 20.0 Growth modules (`subscription_oca*`, `*commission_oca*`, `crm_*`, `delivery_*`, `pos_config_logo`, `sale_*`) + `complete_rental`, `complete_marketing_automation`, `complete_growth_ai` | Done: 21 Growth modules co-installed and tested on Odoo 20 Community ([Growth guide](docs/modules/growth/growth.md)) |
| 9 — Studio | `complete_studio`, `complete_studio_ai` | Done: declarative custom apps, model/view extensions, native automations, addon ZIP export, and AI schema architect tested on Odoo 20 Community ([Studio guide](docs/modules/studio/studio.md)) |
| Track A-UX Wave A (`003`–`013`) | 11 visual & UX parity showcase slices (`stock_barcode`, `mrp_workorder`, `web_grid`/`timesheet_grid`, `web_cohort`/`web_map`, `spreadsheet*`, `web_studio`, `sign`, `planning`, `knowledge`, `helpdesk`, `sale_subscription`/`quality*`/`account_accountant`/`documents`) | Done: **11/11 slices PASS** (`133/133` scenarios) across desktop light/dark and mobile touch, full `clean_room` provenance (`ratio <= 0.05`, `longest_run < 5`), CI 6/6 green |
| Track A-UX Wave B (`014`–`018`) | 5 new clean-room applications / 10 addons (`appointment`, `voip`, `social`, `frontdesk`, `whatsapp`, `complete_consolidation`, `account_batch_payment`, `account_direct_debit`, `account_sepa_direct_debit`, `payment_sepa_direct_debit`) | Done: **5/5 slices PASS** (`82/82` scenarios), CI 6/6 green ([Wave B guide](docs/modules/wave_b_clean_room_apps.md)) |
| Track A-UX Wave C (`019`–`023`) | 5 visual & UX parity slices / 10 addons (`hr_appraisal`, `approvals`, `marketing_automation`, `mrp_plm`, `sale_renting`, `room`, `data_cleaning`, `worksheet`, `quality_control_worksheet`, `maintenance_worksheet`) + `docs/assets/` showcase screenshots (`003`–`023`) | Done: **5/5 slices PASS** (`129/129` scenarios; **Wave A+B+C: `21/21` slices, `344/344` scenarios**), CI 6/6 green |
| Quick Win — Hygiene & TR `100%` (`023b`) | `l10n_tr_nilvera_edispatch_quality` + `l10n_tr_nilvera_einvoice_subscription_sale` (Türkiye `9/9` EE parity), `phonenumbers` inside Odoo venv, `complete_productivity_ai` repointed to `sign`, stale `complete_apps_store` map removed, `web_enterprise` pixel probe stabilized, and 12 superseded legacy `complete_*` duplicates retired | Done — `193` co-installed modules (`79` `addons/`, `111` `oca/`, `3` `upstream/`) |
| Track A-UX Wave D1 (`024-account-reports`) | 3 clean-room dynamic accounting reporting addons (`account_reports`, `account_reports_cash_basis`, `account_reports_spreadsheet`): all 8 expression engines, 6 date scopes, 20 canonical reports, Tax Returns lifecycle, Audit Working Files with embedded `Cycles`/`Balances`/`Spreadsheet` navigation, inline PDF/XLSX/CSV exports, dynamic `ON COMMIT DROP` cash basis, and 1:1 `spreadsheet.mixin` workbooks (without `documents_spreadsheet`), plus canonical `accountant` reporting menus & `complete_consolidation` deduplication + `docs/assets/` gallery | Done — **`34/34` scenarios & `40/40` screens PASS**, **196 total co-installed modules** (`82` `addons/`, `111` `oca/`, `3` `upstream/`), `82/82` provenance records |
| Next Waves (D2–G) | `D2+`: core engines & apps (`account_iso20022`/accounting core, `project_enterprise`, `planning_field_service`, `hr_payroll`, `mrp_mps`, POS displays, `hr_referral`, `equity`, `esg`, `databases`); `E`: cross-app glue bundles; `F`: open-protocol connectors; `G`: Tier-1 country localisations beyond Türkiye | Planned |

The full table is in the [roadmap](docs/roadmap.md).

## License

Complete is licensed under the GNU Affero General Public License, version 3 only (AGPL-3.0-only). See [LICENSE](LICENSE). The files in `docker/` come from the official Odoo Docker recipe and stay under LGPL-3.0; see [docker/NOTICE.md](docker/NOTICE.md).

## Community

Please follow the [Code of Conduct](CODE_OF_CONDUCT.md). Report security problems as described in [SECURITY.md](SECURITY.md).

## Trademark

Odoo is a trademark of Odoo S.A. Complete is an independent project and is not affiliated with or endorsed by Odoo S.A.
