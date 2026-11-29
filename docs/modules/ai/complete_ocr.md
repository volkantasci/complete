# Complete Document OCR Suite (`complete_ocr` & CE Bridges)

Self-hosted document digitization for Odoo 20 Community built on `complete_ai_gateway` and `odoo-ai-gateway`'s multi-document `/api/extract/<doc_type>/2/{parse,get_result,validate}` pipeline.

## Modules

| Module | Document Type | Target Model | Capabilities |
|---|---|---|---|
| `complete_ocr` | Core (`invoice`, `expense`, `applicant`) | `complete.ocr.job`, `complete.ocr.mixin` | Job queue, `/complete_ocr/request_done/<token>` webhook receiver, 2-minute fallback polling cron, reusable `action_ocr_digitize()` / `action_ocr_refresh()` mixin |
| `complete_account_ocr` | `invoice` | `account.move` | Draft vendor bill / customer invoice digitization; Turkish VKN/TCKN (10/11-digit, with or without `TR` prefix), IBAN, and name partner matching; multi-line KDV/VAT percent tax matching; `TL` → `TRY` currency resolution; total-mismatch chatter warnings; batch PDF/image upload wizard (**Accounting → Vendors → Upload Bills (OCR)**) |
| `complete_hr_expense_ocr` | `expense` | `hr.expense` | Draft expense receipt digitization; populates description, date, total amount in currency, currency, expense product by category hint (`meals`, `travel`, `accommodation`, `fuel`, `office`, `communication`), purchase KDV/VAT tax, vendor match, and receipt metadata |
| `complete_hr_recruitment_ocr` | `applicant` | `hr.applicant` | Candidate CV / resume parsing; populates name, email, phone, LinkedIn profile, matches existing `hr.applicant.category` skill tags, and writes structured education, experience, language, and skill summaries to `applicant_notes` and chatter |

## Lifecycle

1. User attaches one or more PDF/image files (PDF, PNG, JPEG, WEBP, TIFF; up to 5 per job) on a draft bill, draft expense, or active applicant — or uploads a batch via **Upload Bills (OCR)** — and triggers OCR digitization.
2. `complete.ocr.mixin` submits base64 payloads to `POST /api/extract/<doc_type>/2/parse` with `webhook_url = <base>/complete_ocr/request_done` and records a `complete.ocr.job` in state `processing`.
3. When `odoo-ai-gateway` finishes OCR + LLM structured extraction, it calls `POST /complete_ocr/request_done/<token>`. If the webhook is unreachable (for example in local development), the **Complete OCR: Poll Processing Jobs** scheduled action polls pending jobs every 2 minutes, or users can click **Refresh OCR** manually.
4. `complete.ocr.job` fetches the result via `/get_result`, invokes `_ocr_apply_result()` on the target record (refusing to mutate posted accounting entries or non-draft expenses), stores the raw JSON and full OCR text on the job for auditability, and acknowledges `/validate`.
