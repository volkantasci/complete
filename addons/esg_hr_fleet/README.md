# ESG HR Fleet (`esg_hr_fleet`)

Auto-install HR/Fleet commuting bridge for ESG. Depends on `esg` and
`hr_fleet` and installs itself when both are present.

## Provides

- Monthly Employee Commuting SQL report with pivot/graph views and menu,
  weekly office-attendance company setting with database constraint.
- Seeded protected Employee Commuting emission factor, fleet emission
  quantity/conflict computation, create guards, settings extension and
  carbon-register/emission-form extensions.
- Security, ACLs, clean-room field widget assets and tests with isolated
  company fixtures (demo-safe).

## Dependencies

`esg`, `hr_fleet`.

## Screenshots

- [Employee Commuting](../../docs/assets/esg_hr_fleet/esg_hr_fleet_commuting.png)

## Provenance

Clean-room implementation for slice 037-wave-d9-equity-esg from the slice
specification (`complete-specs/slices/037-wave-d9-equity-esg`).
