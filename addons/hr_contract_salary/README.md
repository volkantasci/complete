# Salary Configurator

Salary offers, a token-protected public salary configurator, and a gross-to-net
salary calculator for Payroll and Recruitment.

## Features

- **Salary Offers** anchored to Contract Templates and Sign Templates, with ordered
  signatories and contract amendment support.
- **Public Salary Configurator** served at
  `/salary_package/simulation/offer/<offer_id>?token=...` with live Gross, Net,
  Benefits, and Employer Cost simulation.
- **Configurable Benefits** supporting sliders, dropdowns, radio groups, manual
  inputs, and post-signature follow-up activities or sign requests.
- **Personal Information Fields** mapped to employees, employee versions, or bank
  accounts, with required validation and conditional child fields.
- **Salary Summary Sidebar** configured through resume categories and rows.
- **Offer Lifecycle** through In Progress, Partially Signed, Fully Signed, Expired,
  Refused, and Cancelled states, with refusal reasons and scheduled expiration and
  simulation cleanup crons.
- **Offer Analysis** SQL report with status counters for in-progress, partially
  signed, fully signed, refused, expired, and cancelled offers.
- **Sign Integration** linking signature requests to salary offers and updating the
  offer state as signers complete their signatures.
- **Gross-Net Salary Calculator** client action available from the Payroll
  Employees menu.
- **Access and validation (batch 044):** the public configurator redirects a
  logged-out visitor to `/web/login` with the original path as `redirect` when
  the offer's employee has a user (applicant offers stay public); a submit with
  an IBAN-shaped personal-info bank account is validated through the partner
  bank account-type lookup (skipped when the accounting module is unavailable);
  offers without an employee clear the employee version and fall back to the
  default structure and company calendar; recruiters manage signatories of
  offers linked to applicants only; payroll officers without Sign rights see
  the sign-template upload hint without an access error; signing or submitting
  logs the contract change against the new version.
- **Simulation and configurator detail (batch 044):** simulation uses the first
  day of max(today, version date) and simulates flexible calendars on the
  company calendar at the hours-per-week ratio in the employee time zone; the
  salary summary maps `TAXABLE_SALARY_TOTAL` like the other total codes; the
  extra-time-off yearly cost sacrifice ratio counts the version calendar's
  working days in the contract year (leaves included); folded benefits restore
  the server checked state on start and on browser back; the select menu
  template inherits from the web select menu in primary mode.

## Dependencies

`hr_sign`, `http_routing`, `hr_recruitment`, `sign`, `hr_payroll`.

## Screenshots

- [Salary Configurator Portal](../../docs/assets/hr_contract_salary/salary_configurator.png)
- [Mobile Salary Configurator](../../docs/assets/hr_contract_salary/salary_configurator_mobile.png)
