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
| 1 — Platform | Web shell, Gantt, grid, cohort and map views, spreadsheet, worksheet, data cleaning | In progress: the web shell's home menu, top bar and colour scheme, the theme with its dark scheme, the mobile bridge, and the Gantt view's read-only display, its creating, planning, opening and deleting of records, its moving, copying and resizing of pills, its selecting of several cells, creating of several records and side panel of records to schedule, its dependencies between records, with arrows, buffers and rescheduling, the Gantt view of the tracks of Events, the Gantt views of Attendances with their employee rows, their display and what a user does in them, and the Gantt views of Time Off, where a user opens, changes, approves, refuses, deletes, moves, resizes and splits leaves, with creating them there still to follow, are done |
| 2 — AI and OCR | Gateway OLG & OCR extensions (`odoo-ai-gateway`), `complete_ai_gateway`, `complete_ocr`, `complete_account_ocr`, `complete_hr_expense_ocr`, `complete_hr_recruitment_ocr` | Done: self-hosted AI gateway client (HMAC async webhooks, OLG chat, prompt templates, chatter assistant, audit logs) and document OCR for vendor bills/invoices, expenses, and recruitment CVs ([AI Gateway](docs/modules/ai/complete_ai_gateway.md), [OCR suite](docs/modules/ai/complete_ocr.md)) |
| 3 — Finance & Türkiye | 25 OCA 20.0 accounting modules (`oca/`) + 3 LGPL-3 upstream Nilvera e-Fatura/e-Arşiv/e-İrsaliye modules (`upstream/`) + 8 Türkiye statutory modules (`complete_l10n_tr_*`: statements, closing, books, TCMB rates, revaluation, cheques, e-Beyanname declarations, e-Defter XBRL-GL) | In progress: 25 OCA modules (100 % Turkish), 3 Nilvera e-document modules (48/48 tests), and 8 Türkiye statutory modules built and tested (offline GİB v134.0 e-Beyanname & e-Defter XSD/Schematron validation; statutory placements await certified accountant review); see the [accounting guide](docs/modules/accounting.md) |
| 4 — Services | 23 OCA 20.0 Services modules (Helpdesk + SLA + Portal + Rating + Merge, Field Service + Stock/Account/Timesheet/Calendar, Project & Timesheet extensions) + `complete_helpdesk_ai`, `complete_project_gantt`, `complete_planning` | Done: 26 Services modules co-installed and tested on Odoo 20 Community ([Services guide](docs/modules/services/services.md)) |
| 5 — Productivity | 16 OCA 20.0 Documents & Knowledge modules (`dms*`, `document_knowledge`, `document_page*`, `document_url`, `attachment_zipped_download`) + `complete_sign`, `complete_room`, `complete_productivity_ai` | Done: 19 Productivity modules co-installed and tested on Odoo 20 Community including DMS browser tours ([Productivity guide](docs/modules/productivity/productivity.md)) |
| 6 — Operations | 33 OCA 20.0 Operations modules (MRP/MPS `mrp_multi_level*`, Quality `quality_control*_oca`, Preventive Maintenance `maintenance_plan*`, Warehouse/WMS & Multi-Barcode) + `complete_mrp_gantt`, `complete_plm`, `complete_operations_ai` | Done: 36 Operations modules co-installed and tested on Odoo 20 Community ([Operations guide](docs/modules/operations/operations.md)) |
| 7 — People | 9 OCA 20.0 HR & Payroll modules (`payroll`, `payroll_account`, `hr_department_code`, `hr_employee_age`, `hr_employee_document`, `hr_employee_relative`, `hr_course`, `hr_employee_medical_examination`, `hr_job_category`) + `complete_approvals`, `complete_appraisal`, `complete_l10n_tr_payroll` | Done: 12 People & Türkiye Bordro modules co-installed and tested on Odoo 20 Community, including end-to-end MUHSGK GİB XSD validation ([People guide](docs/modules/people/people.md)) |
| 8 — Growth | 18 OCA 20.0 Growth modules (`subscription_oca*`, `*commission_oca*`, `crm_*`, `delivery_*`, `pos_config_logo`, `sale_*`) + `complete_rental`, `complete_marketing_automation`, `complete_growth_ai` | Done: 21 Growth modules co-installed and tested on Odoo 20 Community ([Growth guide](docs/modules/growth/growth.md)) |
| 9 — Studio | `complete_studio`, `complete_studio_ai` | Done: declarative custom apps, model/view extensions, native automations, addon ZIP export, and AI schema architect tested on Odoo 20 Community ([Studio guide](docs/modules/studio/studio.md)) |
| Continuous | Localisation modules, performance, security | Planned |

The full table is in the [roadmap](docs/roadmap.md).

## License

Complete is licensed under the GNU Affero General Public License, version 3 only (AGPL-3.0-only). See [LICENSE](LICENSE). The files in `docker/` come from the official Odoo Docker recipe and stay under LGPL-3.0; see [docker/NOTICE.md](docker/NOTICE.md).

## Community

Please follow the [Code of Conduct](CODE_OF_CONDUCT.md). Report security problems as described in [SECURITY.md](SECURITY.md).

## Trademark

Odoo is a trademark of Odoo S.A. Complete is an independent project and is not affiliated with or endorsed by Odoo S.A.
