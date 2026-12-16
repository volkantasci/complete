# Payroll - Fleet

Auto-install bridge between Complete Payroll and Employee Fleet (slice `033-wave-d5-hr-payroll`, section 3.6).

- Adds the company-dependent **Can be requested** checkbox and the **Catalog Value (VAT Incl.)** field
  on Fleet Vehicle Models (both tracked).
- Extends the vehicle model tree, form (Salary group), and search views of the `fleet` module.
- Seeds the Payroll Dashboard warning `hr_payroll_warning_vehicle_without_running_contract`
  (**Drivers Without Running Contract**) detecting active vehicles assigned to a driver employee
  without an open `fleet.vehicle.log.contract`.

Dependencies: `hr_payroll`, `hr_fleet`. License: AGPL-3.
