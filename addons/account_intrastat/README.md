# Intrastat (`account_intrastat`)

EU cross-border trade compliance reporting for goods and services, built
atop Complete's Accounting Reports (`account_reports`).

## Provides

- Intrastat commodity, service, transport, transaction and region code
  catalogs with date validity and uniqueness constraints.
- Product, unit-of-measure and invoice/vendor-bill Intrastat metadata,
  invoice print details, and dynamic **Intrastat (Goods)** / **Intrastat
  (Services)** reports with direction, extended-mode and VAT filters, XLSX
  export and accounting-return completeness checks.
- Clean-room OWL report filter and invoice-line extra-field widgets,
  dark-mode report styles and tests.

## Dependencies

`account_reports`.

## Screenshots

- [Intrastat Goods Report](../../docs/assets/account_intrastat/intrastat_goods_report.png)
- [Intrastat Services Report](../../docs/assets/account_intrastat/intrastat_services_report.png)
- [Intrastat Codes](../../docs/assets/account_intrastat/intrastat_codes.png)
- [Product Intrastat & UNSPSC](../../docs/assets/account_intrastat/product_intrastat_unspsc.png)
- [Accounting Settings](../../docs/assets/account_intrastat/accounting_settings.png)
- [Intrastat Report Dark](../../docs/assets/account_intrastat/intrastat_report_dark.png)

## Provenance

Clean-room implementation for slice 038-wave-d10-compliance-imports-saas
from the locked slice specification.
