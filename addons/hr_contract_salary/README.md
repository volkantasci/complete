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

## Dependencies

`hr_sign`, `http_routing`, `hr_recruitment`, `sign`, `hr_payroll`.

## Screenshots

- [Salary Configurator Portal](../../docs/assets/hr_contract_salary/salary_configurator.png)
- [Mobile Salary Configurator](../../docs/assets/hr_contract_salary/salary_configurator_mobile.png)
