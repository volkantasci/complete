# Complete Bank Statement OCR

Self-hosted bank statement OCR digitization for Odoo 20 Community, powered by
`complete_ocr` and `odoo-ai-gateway`'s `bank_statement` extraction contract.

## Features

- **Digitize with OCR** and **Refresh OCR** buttons on draft bank statements;
  **Upload Bank Statements (OCR)** wizard under **Accounting → Accounting**.
- Creates or updates a draft `account.bank.statement` with header date, opening/closing
  balances, currency, bank name, and account number, then creates signed
  `account.bank.statement.line` records (inflow positive, outflow negative).
- Partner matching for statement lines by IBAN, Turkish VKN/TCKN, and exact/fuzzy name;
  unmatched lines are kept with a visible **Unmatched Line** state.
- Balance checks (opening/closing vs computed) and currency/journal validation with
  audit notes posted to the statement chatter.

## Dependencies

`complete_ocr`, `complete_ai_gateway`, `account`, `account_statement_base`.
