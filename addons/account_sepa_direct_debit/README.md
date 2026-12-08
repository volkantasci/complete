# SEPA Direct Debit (Complete Clean-Room Edition)

European SEPA Direct Debit (SDD) support for **CORE** (8-week refund right) and **B2B**
(company-only, non-refundable) mandates with pure-Python EPC AT-02 Mod 97-10 Creditor Identifier
validation, 36-month dormancy expiration, ISO 20022 **`pain.008.001.08`** (structured address /
`<BICFI>`) and **`pain.008.001.02`** (unstructured address / `<BIC>`) XML batch export with EPC
Latin transliteration, 2-day minimum lead time and 5-day first-collection amber warning banner,
automated customer pre-notification emails, bank journal pain-version selector and dashboard
pending-collection counter, and printable CORE/B2B mandate PDF templates.

License: AGPL-3.0-only.

## Screenshots

Captured on Odoo 20 Community (`1600x900` desktop light/dark, `390x844` mobile) under `docs/assets/sepa_payments/`:

![SDD Mandates List](../../docs/assets/sepa_payments/01-sdd-mandates-list.png)

![SDD Mandates List (Dark)](../../docs/assets/sepa_payments/01-sdd-mandates-list-dark.png)

![SDD Mandates List (Mobile)](../../docs/assets/sepa_payments/01-sdd-mandates-list.mobile.png)

![SDD Mandate Form](../../docs/assets/sepa_payments/02-sdd-mandate-form.png)

![SEPA Provider Form](../../docs/assets/sepa_payments/05-sepa-provider-form.png)

![Portal IBAN](../../docs/assets/sepa_payments/06-portal-iban.png)
