# People & Türkiye Bordro (Phase 7)

Phase 7 delivers a complete People Management, Employee Approvals, Performance Appraisals,
and Türkiye Statutory Payroll (`Bordro`) & MUHSGK suite on Odoo 20 Community.

## Modules Included

### Ported OCA HR & Payroll Modules (`oca/`, 9 modules)

| Module | Upstream Repo | Capabilities |
|---|---|---|
| `payroll` | `OCA/payroll` | Salary structures, Python salary rules, worked days & leave lines, payslip runs/batches, contribution registers |
| `payroll_account` | `OCA/payroll` | Automatic journal entries per payslip and batch on salary rules (debit/credit accounts, analytic distribution) |
| `hr_department_code` | `OCA/hr` | Unique department codes with code-prefixed search and display |
| `hr_employee_age` | `OCA/hr` | Computed employee age on `hr.employee` |
| `hr_employee_document` | `OCA/hr` | Employee document attachments with HR access-domain isolation |
| `hr_employee_relative` | `OCA/hr` | Employee family & dependent records |
| `hr_course` | `OCA/hr` | Employee training courses, schedules, and attendee tracking |
| `hr_employee_medical_examination` | `OCA/hr` | Occupational health checkups and fitness results |
| `hr_job_category` | `OCA/hr` | Job position categorization |

### Original Complete AGPL-3.0-only Applications (`addons/`, 3 modules)

1. **`complete_approvals`** — Dynamic multi-stage Approval Requests application:
   - Configurable approval types (`complete.approval.type`) with field policies (`optional` / `required` / `none`) for amount, date range, counterparty, and external reference.
   - Supports both **parallel** (quorum `min_approvals`) and **sequential** (strict sequence ordering) reviewer routing, optional automatic employee-manager inclusion, delegation/refusal with reason logging, chatter audit trail, and multi-company isolation.
2. **`complete_appraisal`** — Employee Performance Appraisals & SMART Goals application:
   - Structured review cycles (`complete.appraisal.review`) with self-assessment, manager evaluation, configurable rating scales (`complete.appraisal.scale`), and weighted SMART goals (`complete.appraisal.goal`) with automatic weighted achievement calculation.
   - Optional AI-assisted review synthesis via `complete_ai_gateway` (`action_ai_synthesize_feedback`) with deterministic local fallback when no AI gateway is configured.
3. **`complete_l10n_tr_payroll`** — Türkiye Statutory Payroll (`Bordro`) Engine & MUHSGK Bridge:
   - Configurable annual statutory parameter tables (`complete.tr.payroll.parameter` + `complete.tr.tax.bracket`), pre-seeded for **2025** and **2026** (all rates and ceilings editable via UI upon Official Gazette updates).
   - Pure `Decimal` statutory engine (`tr_payroll_engine.py`) implementing:
     - **5510 sayılı SGK Kanunu (m.81 & m.82, incl. Law No. 7566):** Pro-rated daily floor/ceiling (`7.5×` gross minimum wage in 2025; `9.0×` = `297,270.00 TRY` in 2026), 4/a employee & employer premiums (`20.75%` in 2025; `21.75%` in 2026), unemployment insurance, retired employee SGDP (`7.5%` / `24.75%`), and configurable 5510 Treasury incentive (`4.0%` in 2025; `2.0%` standard / `5.0%` manufacturing configurable in 2026).
     - **193 sayılı GVK (m.103 & m.31):** Cumulative progressive income tax brackets automatically chained across monthly payslips in the same calendar year, plus 1st/2nd/3rd degree disability tax relief.
     - **7349 sayılı Kanun:** Statutory minimum-wage income tax and stamp tax exemptions tracked against the minimum-wage cumulative tax base by calendar month.
     - **488 sayılı Damga Vergisi Kanunu:** Payroll stamp tax (`‰7.59`) net of the minimum-wage exemption.
     - **4632 sayılı Kanun:** Optional 3% BES auto-enrollment deduction on SGK base.
     - **1475 m.14 & 4857 m.17:** Kıdem (ceiling-capped, stamp tax only) and İhbar (2/4/6/8-week notice tiers with marginal GV & stamp tax) severance preview calculator.
   - **One-click MUHSGK Bridge:** `hr.payslip.run.action_populate_muhsgk_declaration()` aggregates verified/done payslips by MUHSGK payment code (`011` Minimum Wage, `012` Other Wages) and payroll stamp tax directly into `complete.tr.declaration` (`complete_l10n_tr_declarations`) ready for GİB `MUHSGK_22` XSD-validated XML generation.

## Verification

All 12 Phase 7 modules are co-installed and verified with `tr_TR` active against Odoo 20 Community,
including end-to-end Payroll → MUHSGK → GİB `MUHSGK_22` XSD validation.

Back to the [roadmap](../../roadmap.md).
