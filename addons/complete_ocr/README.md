# Complete Document OCR Core

Shared OCR job tracking, `/complete_ocr/request_done/<token>` webhook receiver,
2-minute fallback polling cron, and `complete.ocr.mixin` for Odoo 20 Community.

Used by:
- `complete_account_ocr` (vendor bills & customer invoices)
- `complete_hr_expense_ocr` (expense receipts)
- `complete_hr_recruitment_ocr` (applicant CVs & resumes)
- `complete_bank_statement_ocr` (bank statements)
