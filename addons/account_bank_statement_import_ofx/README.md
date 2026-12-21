# Import OFX Bank Statement (`account_bank_statement_import_ofx`)

Clean-room OFX v1 (SGML), OFX v2 (XML) and QFX bank-statement parser
attached to Complete's shipped OCA statement-import framework (Q3 Option A).

## Provides

- Pure-Python clean-room OFX/QFX parser (no external `ofxparse` dependency).
- Format detection/delegation into OCA `account_statement_import_file`
  with no duplicate import wizard.
- Statement account/currency/balance and transaction extraction, partner
  matching and deduplication-friendly transaction identifiers.

## Dependencies

`account_statement_import_file` (auto-install).

## Screenshots

- [Bank Journal OFX/QIF Config](../../docs/assets/account_bank_statement_import_ofx/bank_journal_config.png)
- [Bank Statement OFX/QIF Import](../../docs/assets/account_bank_statement_import_ofx/bank_statement_import.png)

## Provenance

Clean-room implementation for slice 038-wave-d10-compliance-imports-saas
from the locked slice specification.
