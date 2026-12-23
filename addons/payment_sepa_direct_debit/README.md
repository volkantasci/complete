# SEPA Direct Debit Payment Provider (Complete Clean-Room Edition)

Replaces the Odoo 20 Community `payment.payment_provider_sepa_direct_debit` stub with a full
online EUR SEPA Direct Debit checkout provider restricted to SEPA-zone countries, enforcing
Creditor Identifier and IBAN bank-journal checks before enabling Live mode. Provides a public
`/payment/sepa_direct_debit/set_mandate` JSON-RPC endpoint, inline portal IBAN entry, saved
formatted-IBAN payment tokens (`sdd_mandate_id`), automated confirmation emails with PDF mandate
attachments, token auto-archival on mandate close/revoke, and bank-statement-line-triggered
scheduled transaction confirmation. The mandate-binding checkout access token is bound to the
payment transaction id rather than its reference.

License: AGPL-3.0-only.
