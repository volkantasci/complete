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
- Grouped supplementary-unit totals convert each line quantity to the
  product unit of measure, sum per report grouping and round the group sum
  to two decimals once; weight and value aggregates keep their baseline
  rounding.
- Partner VAT values are trimmed for display, and an empty or whitespace-only
  VAT is shown with the unknown-VAT placeholder and excluded by the
  **Partners with VAT numbers** filter without rewriting the stored value.
- Dismissible warning stack for goods and services reports, in report order:
  lines without a transaction code (goods and services lines, no automatic fix
  link), missing product origin (goods lines only), missing transport mode
  (goods lines only), a single partners-without-VAT warning, products without
  a configured weight and products without a matching Intrastat code. Every
  row except the transaction-code row carries an inline link that opens the
  affected invoice lines, moves, partners or products in a filtered list view.
  Origin and transport warnings never fire on services lines, and the
  partners-without-VAT warning lists stored null VAT partners only. The
  report reads the line's own stored transaction code and never falls back to
  the company default transaction code, so the Transaction column stays blank
  and the missing-transaction warning fires for a blank line code even when a
  company default is configured.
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
- [Intrastat Warning Stack](../../docs/assets/account_intrastat/intrastat_warnings.png)
- [Intrastat Warning Stack Mobile](../../docs/assets/account_intrastat/intrastat_warnings.mobile.png)
- [Intrastat Warning Stack Dark](../../docs/assets/account_intrastat/intrastat_warnings.dark.png)

## Provenance

Clean-room implementation for slice 038-wave-d10-compliance-imports-saas
and the batch-042 delta of slice
042-wave-r1-accounting-interfaces-compliance-platform from the locked slice
specifications.
