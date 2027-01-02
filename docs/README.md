# Complete Documentation

Complete rebuilds Odoo 20.0 Enterprise functionality as clean-room, AGPL-3.0 modules for Odoo 20.0 Community Edition. This page maps the documentation set; start with the [README](../README.md) for the project overview and quick start.

## Start here

- [README](../README.md) — project overview, product suites, screenshots and quick start
- [Project Status](status.md) — current metrics, latest delivery waves, CI ledger and open issues
- [Roadmap](roadmap.md) — phases, delivered waves, R1 EE parity evidence, known gaps and upcoming work
- [EE 20.0 Parity](ee-parity.md) — public-source coverage matrix, gap register and next-wave plan against Odoo 20.0 Enterprise
- [Verified Scorecard v1](ee-parity-scorecard.md) — per-app EE parity scorecard, evidence tiers, decisions register and delta template
- [Delivery History](delivery-history.md) — chronological verification ledger
- [Screenshots](screenshots.md) — curated desktop light/dark and mobile captures

## Product guides

| Domain | Guide |
|---|---|
| **Platform, views & apps** | [Platform Views](modules/platform/platform_views.md) · [Apps Store & Compatibility](modules/platform/apps_store_and_compatibility.md) · [Web Shell](modules/web_shell.md) · [Web Theme](modules/web_theme.md) · [Mobile Bridge](modules/mobile_bridge.md) · [Gantt](modules/gantt_view.md) · [Events Gantt](modules/event_track_gantt.md) · [Employee Gantt](modules/employee_gantt.md) · [Attendance Gantt](modules/attendance_gantt.md) · [Time Off Gantt](modules/time_off_gantt.md) · [Timer](modules/timer.md) |
| **Accounting & finance** | [Accounting](modules/accounting.md) · [Purchase Accountant](modules/accounting/purchase_accountant.md) · [MRP Accountant](modules/accounting/mrp_accountant.md) · [Account Follow-up](modules/accounting/account_followup.md) · [Account Budget](modules/accounting/account_budget.md) · [Bank Statement OCR](modules/accounting/bank_statement_ocr.md) · [Finance Dashboards](modules/accounting/finance_dashboards.md) |
| **Türkiye statutory** | [SMMM Review Checklist](modules/l10n_tr/smmm_review_checklist.md) · [Statements](modules/l10n_tr/complete_l10n_tr_statements.md) · [Closing](modules/l10n_tr/complete_l10n_tr_closing.md) · [Legal Books](modules/l10n_tr/complete_l10n_tr_books.md) · [Declarations](modules/l10n_tr/complete_l10n_tr_declarations.md) · [e-Defter](modules/l10n_tr/complete_l10n_tr_edefter.md) · [Rates](modules/l10n_tr/complete_l10n_tr_rates.md) · [Revaluation](modules/l10n_tr/complete_l10n_tr_revaluation.md) · [Cheques](modules/l10n_tr/complete_l10n_tr_cheques.md) |
| **People & HR** | [People](modules/people/people.md) |
| **Operations & supply chain** | [Operations](modules/operations/operations.md) · [Operations Wave 1](modules/operations/ee_operations_wave1.md) · [Workcenter Costing](modules/operations/workcenter_costing.md) |
| **Services, planning & field service** | [Services](modules/services/services.md) · [EE-1 Appointment bridges](modules/services/ee1_appointment_bridges.md) · [EE-2 Appointment bridges](modules/services/ee2_appointment_bridges.md) · [EE-2 Holiday bridges](modules/services/ee2_holiday_bridges.md) · [EE-2 Subscription/rental bridges](modules/services/ee2_subscription_bridges.md) |
| **Productivity, documents & studio** | [Productivity](modules/productivity/productivity.md) · [EE-1 Data Merge](modules/productivity/ee1_data_merge.md) · [EE-2 web-data](modules/productivity/ee2_web_data.md) · [Studio](modules/studio/studio.md) |
| **Growth & omnichannel** | [Growth](modules/growth/growth.md) · [Wave B clean-room apps](modules/wave_b_clean_room_apps.md) |
| **AI & OCR** | [AI Gateway](modules/ai/complete_ai_gateway.md) · [AI Fields & MCP Server](modules/ai/ee2_ai_platform.md) · [AI Web (SEO/transcription)](modules/ai/ee2_ai_web.md) · [OCR Suite](modules/ai/complete_ocr.md) |
| **Turkish localization** | [i18n Rollout](modules/i18n-rollout.md) · [i18n Terms](modules/i18n-terms-tr.md) · [Accounting Terms](modules/accounting-terms-tr.md) |

Every module under `addons/`, `oca/`, and `upstream/` also carries its own `README.md` with scope, models, routes and known limitations.

## Engineering & governance

- [Clean-Room Process](process.md) — tracks, isolation, blind implementation and verification
- [Isolation Model](isolation.md) — layers and controls that keep EE material out of the clean room
- [Module Authoring Guide](module-authoring.md) — manifests, headers, tests and documentation standards
- [Licensing Policy](licensing.md) & [OCA Porting](oca-porting.md) — what may enter the repository and how
- [Slice Runbook](slice-runbook.md) — how a delivery slice is planned, executed, audited and merged
- [Provenance Ledger](../provenance/README.md) — per-module specs, hashes, overlap metrics and approvals
- [OCA Sources](../oca/SOURCES.md) — upstream provenance for `oca/` ports
- [Pilot report](pilot-000-timer.md) — the first end-to-end slice and throughput calibration
- [Handoff notes](handoffs/orchestrator.md) — orchestration context

## Community

- [Contributing](../CONTRIBUTING.md)
- [Code of Conduct](../CODE_OF_CONDUCT.md)
- [Security Policy](../SECURITY.md)

---

Back to the [README](../README.md).