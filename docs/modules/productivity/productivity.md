# Productivity Suite (Phase 5)

Phase 5 delivers Documents (DMS), Knowledge Base (Wiki + Approval + Project/Partner/Tag/Group
extensions), Electronic Signatures, Meeting Room Reservations, and AI Document Q&A / Contract
Review on Odoo 20 Community.

## Modules Included

### Ported OCA Documents & Knowledge Modules (`oca/`, 16 modules)

#### Native Odoo 20.0 Upstream (`OCA/dms@20.0` & `OCA/knowledge@20.0`, 10 modules)

| Module | Upstream Repo | Capabilities |
|---|---|---|
| `dms` | `OCA/dms` | Document storages, hierarchical directories, files, categories, tags, access groups, locking, chatter, preview, portal sharing |
| `dms_auto_classification` | `OCA/dms` | Rule-based automatic document classification |
| `dms_field` | `OCA/dms` | Embedded DMS explorer tabs directly on Odoo records |
| `dms_field_auto_classification` | `OCA/dms` | Auto-classification for embedded DMS fields |
| `hr_dms_field` | `OCA/dms` | Employee DMS folder integration on `hr.employee` |
| `web_editor_media_dialog_dms` | `OCA/dms` | Insert DMS files from the HTML editor media dialog |
| `document_knowledge` | `OCA/knowledge` | Knowledge top-level application menu and access groups |
| `document_page` | `OCA/knowledge` | Hierarchical Wiki / Knowledge Base pages, categories, history, diffs, chatter |
| `document_page_partner` | `OCA/knowledge` | Partner-linked Knowledge Base pages |
| `document_page_reference` | `OCA/knowledge` | Internal cross-page `[[Page]]` linking |

#### Ported 19.0 → 20.0 (`OCA/knowledge@19.0`, 6 modules)

| Module | Upstream Repo | Capabilities |
|---|---|---|
| `document_page_approval` | `OCA/knowledge` | Change-request approval workflow for Knowledge Base edits |
| `document_page_tag` | `OCA/knowledge` | Tagging and filtering on Knowledge Base pages |
| `document_page_group` | `OCA/knowledge` | Per-category security group restrictions on Knowledge pages |
| `document_page_project` | `OCA/knowledge` | Project-linked Knowledge Base pages and kanban/form counters |
| `document_url` | `OCA/knowledge` | Attach external URLs as documents directly from chatter |
| `attachment_zipped_download` | `OCA/knowledge` | Bulk ZIP download of selected attachments |

### Original Complete AGPL-3.0-only Applications (`addons/`, 3 modules)

1. **`complete_sign`** — Standalone Electronic Signature & Document Signing application:
   - Reusable templates (`complete.sign.template`), participant roles (`complete.sign.role`), and signature field slots.
   - Multi-signer requests (`complete.sign.request`) supporting **sequential** (strict step order) and **parallel** routing, unique participant tokens, decline reasons, and automatic expiration checks.
   - Cryptographic tamper detection: source document SHA-256, per-signer SHA-256, chained immutable audit trail (`complete.sign.event`), final completion seal SHA-256, and `action_verify_integrity()`.
2. **`complete_room`** — Standalone Meeting Rooms & Resource Booking application:
   - Multi-office rooms (`complete.room.space`, `complete.room.office`), equipment tags (`complete.room.amenity`), and live occupancy tracking (`is_occupied_now`, `next_booking_start`).
   - Strict double-booking conflict prevention, quick-book helper, check-in & early-release workflow, and automatic synchronization with Odoo `calendar.event`.
3. **`complete_productivity_ai`** — Self-hosted AI Productivity Bridge via `complete_ai_gateway`:
   - `dms.file`: AI document summarization, entity extraction, and interactive Document Q&A (supports plain text, HTML, CSV/JSON/XML, Markdown, and PDF extraction).
   - `document.page`: AI Knowledge article summarization and actionable takeaways.
   - `complete.sign.request`: Pre-signature AI contract overview and risk highlights.

## EE-1 parity additions (2026-12-31)

- **Website Sign & WMS Accounting Merge** — `website_sign` adds a public `/sign/request` webpage reusing the `sign` signer flow; `data_merge_stock_account` guards product merges that may affect inventory valuation; the Data Merge UI browser test covers the Duplicates queue. See [EE-2 web-data design](ee2_web_data.md).
- **Data Merge module surface** — `data_merge` is a thin EE-name compatibility module; `data_merge_crm`, `data_merge_helpdesk`, `data_merge_project` and `data_merge_utm` bridge CRM leads, helpdesk tickets, project tasks and UTM models into the deduplication engine already implemented in `data_cleaning` (`data_merge.*`). No engine duplication; CRM merges delegate to the native CRM merge. See [EE-1 Data Merge design](ee1_data_merge.md).

## Verification

All 19 Phase 5 modules are co-installed and verified with `tr_TR` active against Odoo 20 Community,
including headless Chrome browser tours for `dms` and `dms_field`.

Back to the [roadmap](../../roadmap.md).
