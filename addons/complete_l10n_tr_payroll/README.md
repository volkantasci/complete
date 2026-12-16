# Complete Türkiye Payroll (`complete_l10n_tr_payroll`)

Türkiye statutory payroll calculation engine and MUHSGK declaration bridge for Odoo 20 Community,
built on top of canonical `hr_payroll`, `hr_payroll_account`, and `complete_l10n_tr_declarations`.

## Statutory Coverage

- **5510 sayılı SGK Kanunu (m.82):** Pro-rated daily SGK floor/ceiling (7.5× gross minimum wage),
  standard 4/a employee & employer premiums, unemployment insurance, retired employee SGDP
  (7.5% / 24.75%), and optional 5510 Treasury incentive.
- **193 sayılı Gelir Vergisi Kanunu (m.103 & m.31):** Cumulative year-to-date progressive income
  tax brackets automatically chained across monthly payslips, plus 1st/2nd/3rd degree disability
  tax relief deductions.
- **7349 sayılı Kanun:** Statutory minimum-wage income tax and stamp tax exemptions tracked
  against the minimum-wage cumulative bracket for each calendar month.
- **488 sayılı Damga Vergisi Kanunu:** Payroll stamp tax (‰7.59) net of the minimum-wage exemption.
- **4632 sayılı Kanun:** Optional 3% BES auto-enrollment employee deduction.
- **1475 m.14 & 4857 m.17:** Kıdem (severance ceiling, stamp tax only) and İhbar (2/4/6/8-week
  notice tiers with marginal GV and stamp tax) severance preview calculator.
- **MUHSGK Bridge:** One-click aggregation from `hr.payslip.run` into a `complete.tr.declaration`
  (MUHSGK codes `011` / `012` + payroll stamp tax) ready for GİB `MUHSGK_22` XSD-validated XML
  generation.

## License

AGPL-3.0-only.
