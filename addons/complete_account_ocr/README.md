# Complete Accounting OCR

Self-hosted vendor bill and customer invoice OCR digitization for Odoo 20 Community,
powered by `complete_ocr` and `odoo-ai-gateway`.

## Features

- **Digitize with OCR** and **Refresh OCR** buttons directly on draft vendor bills,
  customer invoices, and credit notes.
- **Turkish-ready partner matching** by 10-digit VKN / 11-digit TCKN (with or without
  `TR` prefix), IBAN (`res.partner.bank`), and exact/fuzzy partner name.
- **Multi-line extraction** with automatic KDV/VAT percent tax matching (`account.tax`),
  currency resolution (including `TL` → `TRY`), and total-mismatch audit notes in chatter.
- **Batch PDF/Image Upload Wizard** under **Accounting → Vendors → Upload Bills (OCR)**.
