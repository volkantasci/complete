# EE-2 AI Web — `complete_ai_website` & `complete_ai_transcription`

Clean-room Odoo 20 Community modules for two P1 AI web gaps: **SEO Fill with AI** on
website pages and **audio transcription** (speech-to-text) via the self-hosted
`odoo-ai-gateway`. Both modules call `complete_ai_gateway` only — Odoo never talks to
OpenRouter or any provider directly and stores no API keys.

## Public sources

- Odoo 20 documentation, *Search Engine Optimization (SEO)* —
  `content/applications/websites/website/structure/seo.rst` (odoo/documentation, branch
  `20.0`): *"Click Fill with AI to automatically generate a meta title, a description, and
  get keyword suggestions."*
- Odoo 20 documentation, *AI voice transcription* —
  `content/applications/productivity/ai/voice.rst`: voice transcripts can be created in
  the Description/Notes fields of records and Knowledge articles; the recorded audio is
  discarded after transcription.
- Odoo 20 Community `website` addon source (image `localhost/complete-odoo:20.0-20261223`):
  `website.seo.metadata` mixin (`website_meta_title`, `website_meta_description`,
  `website_meta_keywords`, `is_seo_optimized`, `seo_name`),
  `website.page` (`_inherits = {"ir.ui.view": "view_id"}`), `ir.ui.view` (inherits the
  SEO metadata mixin), `views/website_pages_views.xml` (`website_pages_form_view`),
  `static/src/components/dialog/seo.js|xml` (`OptimizeSEODialog`, `TitleDescription`,
  `seoContext`, `autoFill()`), `controllers/main.py` (`/website/get_seo_data`,
  `/website/seo_suggest`), `security/website_security.xml`
  (`group_website_restricted_editor`, `group_website_designer`), `data/ir_asset.xml`,
  `__manifest__.py` (`website.assets_editor` bundle).
- `odoo-ai-gateway` repository (read-only): `app/main.py` (`POST /api/odoo_ai/1/get_transcription`
  via `handle_jsonrpc`), `app/service.py::transcription` (params `audio` base64,
  `mimetype`, optional `language`; result `{"text": ...}`), `app/provider.py::transcribe`
  (forwards base64 audio as multipart to the OpenAI-compatible `/audio/transcriptions`
  endpoint; maps `audio/mp3`/`audio/x-mp3` to `audio/mpeg`), `app/protocol.py` (JSON-RPC
  2.0 envelope, error codes `-32602` BadRequest, `-32004` UnsupportedFeature, `-32001`
  ProviderError), `README.md` (route table, `TRANSCRIPTION_ENABLED`,
  `TRANSCRIPTION_PROVIDER=openrouter`, `TRANSCRIPTION_MODEL=microsoft/mai-transcribe-2`,
  402 minimum-balance note).
- `complete_ai_gateway` in this repository: `complete.ai.gateway` JSON-RPC client
  (`_jsonrpc`, `complete_sync`, `_log_call`), `complete.ai.log`,
  `complete_ai_gateway.menu_complete_ai_root` menu.

## API shape

### `complete_ai_gateway` addition (minimal edit, `addons/complete_ai_gateway/models/ai_gateway.py`)

```python
complete.ai.gateway.transcribe(audio_b64, mimetype="audio/mpeg", language=None,
                               res_model=None, res_id=None) -> {"text": str, "raw": dict}
```

- Calls `POST {endpoint}/api/odoo_ai/1/get_transcription` with JSON-RPC params
  `{"audio": <base64 without data: prefix>, "mimetype": <audio/*>, "language": <code>?}`.
- Strips a `data:<mime>;base64,` prefix, rejects empty audio with `UserError`, stores the
  result text, and logs a `complete.ai.log` row with `operation="transcribe"`,
  `endpoint_path="/api/odoo_ai/1/get_transcription"`, target `res_model`/`res_id`.
- Errors reuse the gateway JSON-RPC error handling (`UserError` with the gateway message,
  logged as `status="error"`).

### `complete_ai_website`

- OWL patch `TitleDescription.prototype.autoFill` (bundle `website.assets_editor`,
  `static/src/js/seo_fill_with_ai_patch.js`): calls `/complete_ai_website/generate_seo`
  and sets `seoContext.title`, `seoContext.description`, and merges `seoContext.keywords`
  when the corresponding dialog `canEdit*` flags allow; shows a notification on success
  or failure. Persisting stays CE's Save button.
- JSON-RPC route `POST /complete_ai_website/generate_seo` (`auth="user"`, `website=True`):
  `{res_model, res_id, lang?}` → `{title, description, keywords, language, content_chars}`.
- JSON-RPC route `POST /complete_ai_website/apply_seo`: `{res_model, res_id, values}` →
  dict of written fields.
- Model `complete.ai.website.seo` (AbstractModel): `generate_seo(res_model, res_id, lang=None)`
  and `apply_seo(res_model, res_id, values)`. Content = display name + `subtitle`/
  `description`/`description_short` + `view_id.arch` (website.page) or `arch` +
  current meta values, stripped with `html2plaintext` and capped at 6,000 characters
  (the URL alone is not treated as page content).
- Prompt: system instructions (language + JSON schema) + user message with page content
  and current meta; request schema: `{title: string, description: string, keywords: string[]}`,
  `required: [title, description, keywords]`, `usage="seo"`. Calls
  `complete.ai.gateway.complete_sync(...)` (`POST /api/odoo_ai/1/get_completions_sync`).
- Output normalization: markdown-fenced / preamble-wrapped JSON tolerated; title ≤ 70
  chars (fallback to current title / display name), description ≤ 160 chars, keywords
  deduplicated (case-insensitive), max 7, each ≤ 60 chars; all-empty result raises.
- Backend: `website.page` form gets an SEO group (three meta fields + **Fill SEO with AI**)
  calling `website.page.action_complete_ai_fill_seo()` → `view_id.action_complete_ai_fill_seo()`
  (inherited on `website.seo.metadata`, so blog posts, products, events, … get the same
  action) → `generate_seo` + `apply_seo` + success notification.

### `complete_ai_transcription`

- Model `complete.ai.transcription` (job): `name`, `company_id`, `user_id`, `attachment_id`,
  `audio_filename`, `mimetype`, `audio_size`, `language`, `state` (`draft`/`done`/`error`),
  `transcript`, `error_message`, `transcribed_at`, `target_model`, `target_res_id`,
  `target_field`; `_create_job_from_audio(...)`, `_run_transcription()`, `action_transcribe()`,
  `action_retry()`, `action_open_target()`.
- Limits: max 20 MB; allowed extensions `.mp3 .mpga .mpeg .m4a .mp4 .wav .ogg .webm .flac .aac`;
  MIME must be `audio/*` (or inferred from the filename); empty audio rejected.
- Wizard `complete.ai.transcription.wizard` (transient): `audio` binary, `audio_filename`,
  `language`, `insert_target` (`chatter` / `field` / `transcript`), `target_field_name`,
  `transcript`, `job_id`, `state`, `error_message`. `action_transcribe()` creates the job,
  calls `gateway.transcribe` with base64 audio + mimetype (from filename) + language, and
  returns the wizard with the transcript; `action_insert()` posts a `mail.mt_note` chatter
  body (escaped `<p><strong>Audio Transcription</strong></p>` + `<br/>`-joined text),
  appends to a Text field, writes escaped `<p>` paragraphs to an Html field, truncates to
  field `size` for Char fields, or keeps it on the job only.
- Generic entry: `mail.thread` mixin extension `action_open_ai_transcription()` opens the
  wizard bound to the record (`default_res_model`, `default_res_id`, `default_insert_target`
  = `chatter` when `message_post` exists, first writable text/html field as
  `default_target_field_name`); a **Transcribe Audio** header button on the `res.partner`
  form and an action-menu server action `Transcribe Audio` bound to `res.partner`.
- Menus: **AI Gateway → Audio Transcriptions** (job list/form) and **New Transcription**
  (wizard).

## Permissions

- Website: `generate_seo`/`apply_seo` require `website.group_website_restricted_editor` or
  write access on the record, and the model must carry `website_meta_title` and
  `website_meta_description`; otherwise `UserError` (JSON-RPC error). Routes are
  `auth="user"` with CSRF (standard for `jsonrpc` `/web/dataset/call_kw`-style calls) and
  unauthenticated calls get a JSON-RPC error.
- Transcription: job access for `base.group_user` restricted to the user's companies
  (`complete_ai_transcription/security/ir.access.csv`); wizard CRUD for internal users;
  inserting requires write access on the target record; only internal users may open the
  wizard; cross-company transcription is rejected.

## Error handling

- Gateway unreachable / HTTP ≥ 400 / invalid JSON / JSON-RPC error → `UserError` with the
  gateway message; audit log row `status="error"`.
- Transcription job records `state="error"` and `error_message` before re-raising; empty
  transcript → `error` and `UserError`.
- Website: invalid JSON / empty output / no page content / missing perm → `UserError`; the
  dialog catch shows a danger notification (no partial writes).

## Limitations

- **No real LLM / STT in CI**: all tests mock `requests.post` on
  `complete_ai_gateway.models.ai_gateway` with documented JSON-RPC envelopes; live
  gateway + provider keys are required in production.
- **Image generation is out of scope** (owner decision; gateway rejects it too).
- **No browser microphone capture** in the web client (binary file upload widget); no
  real-time/streaming transcription (`get_realtime_session_token` not used), no meeting
  summaries/diarization, no Knowledge/HTML-editor powerbox integration.
- **Audio size limit 20 MB** (conservative OpenAI-compatible Whisper upload ceiling) and
  audio MIME/extension allow-list; audio attachment kept with the job for audit.
- **Website content extraction** is text-only (arch HTML via `html2plaintext`, name,
  description/subtitle, URL, current meta); JS-rendered/included snippets are not fetched.
- **No auto-save / auto-translate** for SEO: generation fills the dialog fields only;
  CE Save writes the current language. Prompt language is passed to the model; no
  localized prompt variants.
- **No bulk SEO** from the list view, no OpenGraph image suggestions.
- **`tr.po`** for both new modules is deferred to the next i18n wave (NOT DONE).
- **minimal edit to `complete_ai_gateway`**: `transcribe()` method (+ README bullet + one
  test) — see path references in the implementer report.

## Provenance pointers

- `provenance/complete_ai_website.yaml`, `provenance/complete_ai_transcription.yaml`
  (`track: original`, overlap 0 note, implementer session, dates, approvals).
- Work order: `complete-coord/ee-parity-r1/work-orders/ee2-ai-web.md`; WOA run
  `20270102-112822-912110` (supervisor-managed); shared task `task-133`.
