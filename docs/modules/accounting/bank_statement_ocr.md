# Bank Statement OCR (`complete_bank_statement_ocr`)

## Purpose

Digitize bank statement PDFs/images on the Complete side using the owner's
`odoo-ai-gateway` `bank_statement` OCR document type delivered through
`complete_ai_gateway` and `complete_ocr`. Results become draft
`account.bank.statement` and `account.bank.statement.line` records for review
in bank reconciliation; OCR never posts statements or journal entries.

## Gateway contract

- `POST /api/extract/bank_statement/2/parse` with `documents: [base64, ...]` and
  optional `webhook_url`; returns a `document_token` for a job kept in gateway memory.
- `POST /api/extract/bank_statement/2/get_result` returns `status` and `results[0]`
  with `balance_start`, `balance_end`, `date`, `currency`, `bank_name`,
  `account_number`, `statement_lines`, `full_text_annotation`, `extraction`.
- Header fields are wrapped as `{selected_value: {content}, candidates: []}` with
  nulls preserved; `statement_lines` is a plain list of `{date, amount, description,
  reference, partner_name, balance}` with signed amounts and ISO dates.
- `POST /api/extract/bank_statement/2/validate` acknowledges a completed job.
- `complete_ocr` stores the `complete.ocr.job` state in Odoo; gateway jobs are
  in-memory and lost on gateway restart (re-digitize the statement if a job vanishes).

## Field mapping

| OCR result | Odoo target |
|---|---|
| `balance_start` | `account.bank.statement.balance_start` |
| `balance_end` | `account.bank.statement.balance_end_real` |
| `date` | `account.bank.statement.date` (falls back to the first line date) |
| `currency` | validated against the journal/company currency; mismatch is an error |
| `bank_name`, `account_number` | `account.bank.statement.reference` when empty |
| `statement_lines[].date` | `account.bank.statement.line.date` |
| `statement_lines[].amount` | `account.bank.statement.line.amount` (signed) |
| `statement_lines[].description` / `reference` | `payment_ref` / `ref` |
| `statement_lines[].partner_name` | `partner_name`, and input to partner matching |

## Partner matching

Statement lines are matched in order: IBAN found in description/reference against
`res.partner.bank.sanitized_account_number`; Turkish VKN/TCKN (10/11 digits, with or
without `TR`) against `res.partner.vat`; exact then case-insensitive/fuzzy name match
of `partner_name`. Matched lines get `partner_id` and `ocr_match_state = matched`.
Unmatched lines keep `partner_name`, are flagged `ocr_match_state = unmatched`, and
are filterable via **Unmatched OCR Lines**.

## Balance and error policy

- Missing opening balance: keeps the computed opening balance and posts a warning note.
- Missing closing balance: leaves the computed ending balance and posts a warning note.
- Closing balance differing from computed `balance_start + sum(lines)` by more than
  0.05: statement stays draft and incomplete (`is_complete = False`), and chatter
  records both OCR and computed amounts for review.
- Previous-statement mismatch is surfaced via `is_valid = False` plus a chatter note.
- Unreadable/empty OCR result, unsupported currency, or journal/currency mismatch
  raise a visible error and leave the statement without OCR lines.
- Re-digitizing a draft statement replaces only previous OCR lines (identified by
  `ocr_line_key`); manual lines are preserved.

## Limitations

- Gateway OCR jobs are in-memory; a gateway restart loses pending jobs.
- OCR variance: amounts/dates/partners may be misread; the draft statement requires
  human review before posting.
- No online bank sync/feeds; only uploaded PDF/JPEG/PNG statements via the gateway.
- IBAN/VKN matching depends on data present in the statement text and partner master.
