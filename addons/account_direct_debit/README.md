# Direct Debit Mandates (Complete Clean-Room Edition)

Base customer direct debit mandate registry (`account.direct.debit.mandate`) with unique
authorization identifiers, full lifecycle transitions (`draft`, `active`, `cancelled`, `revoked`,
`closed`), multi-company trusted bank-account and permission validation guards, draft-only delete
protection, one-off auto-closing, scheduled 30-day deduplicated expiration reminders, rendered
Send & Print wizard with printable QWeb PDF attachments, invoice footer notices, and
Register Payment availability alert banners.

Confirming a direct-debit payment without a customer raises a clear user error requiring a customer
before the payment can be confirmed.

License: AGPL-3.0-only.
