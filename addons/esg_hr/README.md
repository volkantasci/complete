# ESG HR (`esg_hr`)

Auto-install HR social-metrics bridge for ESG. Depends on `esg` and `hr` and
installs itself when both are present.

## Provides

- Read-only `esg.employee.report` SQL view with normalized hourly wages,
  leadership-depth/team-leader computation, sex parity and pay-gap measures.
- Sex Parity graph and Pay Gap pivot actions/menus, dashboard Sex Parity
  Chart.js box and HR disclosure/placeholder data for the ESG report.
- Security, ACLs, clean-room dashboard assets and tests with isolated
  company fixtures (demo-safe).

## Dependencies

`esg`, `hr`.

## Screenshots

- [Sex Parity](../../docs/assets/esg_hr/esg_hr_sex_parity.png)
- [Pay Gap](../../docs/assets/esg_hr/esg_hr_pay_gap.png)

## Provenance

Clean-room implementation for slice 037-wave-d9-equity-esg from the slice
specification (`complete-specs/slices/037-wave-d9-equity-esg`).
