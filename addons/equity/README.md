# Equity (`equity`)

Corporate governance and cap-table application: share classes, securities
transactions, valuations, beneficial ownership (UBO) and a tokenized
shareholder portal. Depends on `portal` and is a standalone application.

## Provides

- Securities classes (shares and options), issuance/transfer/exercise/cancel
  transactions, valuation history and a SQL-backed dynamic Cap Table with
  company/security/holder drill-downs.
- UBO compliance lifecycle: partner beneficial-owner inline list, send/request
  UBO form activity, tokenized `/my/ubo` and `/my/equity/<company>` portal
  routes, document upload and PDF UBO report.
- Valuation chart widgets, clean-room SVG artwork, portal templates,
  multi-company security and backend/portal dark and mobile styles.

## Dependencies

`portal`.

## Screenshots

- [Equity Dashboard](../../docs/assets/equity/equity_dashboard.png)
- [Cap Table](../../docs/assets/equity/equity_cap_table.png)
- [Transaction Form](../../docs/assets/equity/equity_transaction_form.png)
- [Portal Company](../../docs/assets/equity/equity_portal_company.png)
- [Cap Table Dark](../../docs/assets/equity/equity_cap_table_dark.png)

## Provenance

Clean-room implementation for slice 037-wave-d9-equity-esg from the slice
specification (`complete-specs/slices/037-wave-d9-equity-esg`).
