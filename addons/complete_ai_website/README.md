# Complete AI Website (`complete_ai_website`)

**"Fill with AI"** for the Website SEO dialog, powered by the self-hosted
`odoo-ai-gateway`. Odoo 20 Community; AGPL-3.0-only.

## What it does

Public Odoo documentation (Website → Site → Optimize SEO) describes *Fill with AI*:
"Click Fill with AI to automatically generate a meta title, a description, and get
keyword suggestions." CE ships the button and a local keyword heuristic; this module
upgrades the button so the title, description and keyword suggestions come from the
Complete AI Gateway (`POST /api/odoo_ai/1/get_completions_sync`) grounded on the
actual page content and current meta values.

- **Frontend SEO dialog** (`OptimizeSEODialog` → `TitleDescription.autoFill`): a small
  OWL patch in the `website.assets_editor` bundle replaces the local heuristic with a
  JSON-RPC call to `/complete_ai_website/generate_seo`. The generated title, description
  and keywords fill the same `seoContext` fields the dialog already binds to; the user
  reviews and clicks **Save** as before (no silent writes, no auto-publish).
- **Backend page form** (`website.page`): an SEO group with the three meta fields and a
  **Fill SEO with AI** button (`action_complete_ai_fill_seo`) that generates and applies
  the metadata immediately (`website_meta_title`, `website_meta_description`,
  `website_meta_keywords`).
- **JSON-RPC endpoints** (auth `user`, website-aware): `/complete_ai_website/generate_seo`
  (`{res_model, res_id, lang?}` → `{title, description, keywords, language,
  content_chars}`) and `/complete_ai_website/apply_seo` (`{res_model, res_id, values}` →
  applied fields).
- **Model helper** `complete.ai.website.seo` (AbstractModel):
  `generate_seo(res_model, res_id, lang=None)` collects page content from the record
  (display name, description/subtitle, view arch/HTML stripped to text, current meta
  values, capped at 6,000 chars), asks the gateway with a JSON schema (`title`,
  `description`, `keywords`), and normalizes the output (title ≤ 70 chars, description
  ≤ 160 chars, deduplicated keywords, max 7). It tolerates markdown-fenced or
  preamble-wrapped JSON. `apply_seo(res_model, res_id, values)` normalizes and writes
  the three SEO fields.
- **Works on any `website.seo.metadata` record** (website pages, blog posts, products,
  events, …) via the inherited `action_complete_ai_fill_seo()` action;
  `website.page` delegates to its `view_id` like CE does for translations.

## Configuration

Install `complete_ai_gateway` and configure its URL in **Settings → General Settings →
Complete AI Gateway**. The gateway routes chat completions to its configured
provider/model (OpenRouter / DeepSeek V4.1 Flash 1214 per the owner decision); Odoo
never calls OpenRouter directly and stores no API key.

## Permissions

- `generate_seo` / `apply_seo` and the endpoints require either the website
  **Restricted Editor** group or write access on the target record; otherwise a
  `UserError` (JSON-RPC error) is returned. Only models with `website_meta_title` /
  `website_meta_description` are accepted.
- The dialog patch only writes the in-memory `seoContext`; persisting still goes
  through CE's own Save (which enforces the website editor permissions).
- The backend button is visible on the `website.page` form and runs with the calling
  user's access rights.

## Limitations

- **No real LLM in CI**: tests mock `requests.post` on `complete_ai_gateway.models.ai_gateway`
  with the documented JSON-RPC envelope; a live gateway/provider key is required in production.
- **English prompt / JSON schema**: the prompt asks the model to answer in the page
  language; no per-language prompt variants yet.
- **Content extraction** is text-only: view arch HTML stripped with `html2plaintext`,
  display name, description/subtitle fields, URL and current meta. Snippets/blocks
  rendered dynamically by JS or snippets included via t-call are not fetched.
- **No auto-save / auto-translate**: generation only proposes meta values; saving and
  multi-language translation of meta fields stay CE behavior (the dialog Save writes
  the current language, as CE does).
- **No page-level AI assistant, no website importer, no image generation** (out of scope).
- **`tr.po`** translation is deferred to the next i18n wave.
- **Not covered**: OpenGraph image suggestion, social preview AI text, bulk SEO for
  pages in the backend list view.
