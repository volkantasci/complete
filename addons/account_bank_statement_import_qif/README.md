# Import QIF Bank Statement (`account_bank_statement_import_qif`)

Clean-room Quicken Interchange Format (`.qif`) bank-statement parser
attached to Complete's shipped OCA statement-import framework (Q3 Option A).

## Provides

- Pure-Python clean-room QIF parser with `!Type:` format detection and
  delegation of other formats to OCA parsers.
- Journal-level QIF decimal-separator and date-format (`dd/mm/yy` /
  `mm/dd/yy`) settings with header, amount and date parsing.
- Deduplication-friendly transaction identifiers and clean error handling.

## Dependencies

`account_statement_import_file`.

## Screenshots

- [Bank Journal OFX/QIF Config](../../docs/assets/account_bank_statement_import_qif/bank_journal_config.png)
- [Bank Statement OFX/QIF Import](../../docs/assets/account_bank_statement_import_qif/bank_statement_import.png)

## Provenance

Clean-room implementation for slice 038-wave-d10-compliance-imports-saas
from the locked slice specification.
