# Phase 4 — Services Suite

Complete's Services phase combines Complete's standalone clean-room `helpdesk` application, 15 ported OCA 20.0 modules (`oca/`), and 3 original AGPL-3.0-only apps (`addons/`) built on Complete's Phase 1 `web_gantt` and Phase 2 `complete_ai_gateway`.

## Clean-Room & OCA 20.0 Services Modules

- **Helpdesk (`addons/helpdesk`):** Standalone AGPL-3.0-only Helpdesk application (`helpdesk.team`, `helpdesk.ticket`, `helpdesk.stage`, `helpdesk.sla`, `helpdesk.sla.status`, `helpdesk.tag`, `helpdesk.tag.assignment`) with personal KPI Overview dashboard, multi-view ticket management (Kanban, List, Activity, Pivot, Graph, Cohort, Form), working-hours SLA policies with stage-pause exclusions, three auto-assignment strategies, email alias gateway & response-time tracking, per-stage customer satisfaction ratings, auto-close reminders, SQL analytics, and Customer Portal (`/my/tickets`, `/my/ticket/<id>`).
- **Field Service (`OCA/field-service`, 7 modules):** `base_territory`, `fieldservice`, `fieldservice_project`, `fieldservice_account`, `fieldservice_stock`, `fieldservice_timesheet`, `fieldservice_calendar` — service orders, workers, teams, territories, locations, equipment, calendar dispatch, parts inventory (`stock.move`), timesheets, and invoicing.
- **Project & Timesheets (`OCA/project` & `OCA/timesheet`, 8 modules):** `project_key`, `project_task_default_stage`, `project_department`, `project_task_stage_auto_state`, `hr_employee_cost_history`, `hr_timesheet_task_domain`, `sale_timesheet_invoice_link`, `hr_timesheet_time_control` — readable task keys (`PRJ-101`), default project stages, department categorization, auto-state sync, historical employee costs, timesheet invoice linkage, and start/stop time control.

## Original Complete Services Apps (`addons/`)

- **`complete_helpdesk_ai`**: Adds **AI Triage** (structured JSON summary, priority/category/team suggestions, editable customer draft reply via `complete_ai_gateway`), **Send Draft Reply**, and the interactive **AI Assistant** directly on `helpdesk.ticket`.
- **`complete_project_gantt`**: Adds Gantt timeline scheduling (`gantt_date_start` → `date_deadline`) with task dependency arrows (`depend_on_ids` / `dependent_ids`) across project task actions, powered by `web_gantt`.
- **`complete_planning`**: Standalone AGPL-3.0-only **Planning** application (`complete.planning.role`, `complete.planning.slot`) with Gantt scheduling by employee or role, open shift claiming, double-booking overlap conflict detection, chatter publish workflow, and idempotent previous-week copying.

## EE-1 parity additions (2026-12-31)

- **Appointment bridges** — `website_appointment` (per-website publication, Published ribbon, `/appointment` filtering), `appointment_crm` (Create Opportunity -> CRM opportunity with salesperson, contact and booking answers), and `appointment_hr_recruitment` (applicant Meetings smart button, Schedule Interview actions, self-service interview link). See [EE-1 Appointment bridges](ee1_appointment_bridges.md).
