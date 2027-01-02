# EE-2 AI platform — AI fields and MCP server

Clean-room design for two Odoo 20 Community modules that close the self-hostable
AI platform gaps identified in the EE parity assessment:

- **`complete_ai_fields`** — generate or suggest record field values from
  record context and a prompt via the self-hosted `complete_ai_gateway`.
- **`complete_ai_mcp`** — expose an allow-listed set of Odoo models to external
  MCP clients over JSON-RPC 2.0 / HTTP.

No Enterprise source was read; no Enterprise identifiers are used. The
implementation is original work derived from public documentation and the
existing Complete AI stack.

## Public sources

| Source | URL / reference | Used for |
|---|---|---|
| Odoo 20 documentation — AI fields | https://www.odoo.com/documentation/20.0/applications/productivity/ai/fields.html (accessed 2027-01-02) | Concept: an AI field is a field with a prompt; compute/refresh via an AI icon; a daily scheduled action fills empty text/property AI fields; field types text, multiline, HTML, integer, decimal, monetary, date, datetime, checkbox, many2one, tags; prompt references record fields via the `/field` selector; warning when the AI cannot complete the request |
| Model Context Protocol specification 2025-06-18 | https://modelcontextprotocol.io/specification/2025-06-18/basic , `/basic/lifecycle`, `/basic/transports`, `/server/tools` (accessed 2027-01-02) | JSON-RPC 2.0 messages; `initialize` lifecycle and version negotiation; `notifications/initialized`, `ping`; `tools/list` (name/title/description/inputSchema/annotations, cursor pagination); `tools/call` (content text, structuredContent, `isError` tool errors vs JSON-RPC protocol errors); Streamable HTTP POST/GET/DELETE, 202 for notifications, `MCP-Protocol-Version` header, Origin validation, rate limits |
| Odoo 20 Community source | `odoo/addons/base` (`ir.config_parameter`, `res.groups`, `ir.access`, `ir.model`, `ir.ui.view`, `ir.cron`), `odoo/http` (`make_json_response`, `auth="public"`, `csrf=False`) | ORM/view/security APIs; Odoo 20 renamed record rules/access rights into `ir.access` (CSV `id,name,model_id,group_id/id,operation,domain`) and group scopes into `res.groups.privilege` |
| Existing Complete AI stack (`complete_ai_gateway`) | worktree `addons/complete_ai_gateway/models/ai_gateway.py` | `complete.ai.gateway.complete_sync(messages, *, usage, res_model, res_id)` JSON-RPC client returning `{"text", "raw"}`; `complete.ai.log` audit; settings parameters; no direct OpenRouter calls |

The public docs page also mentions Studio/Properties-based AI fields. Studio is
an Enterprise app and property fields cannot be added by a clean-room module
through public APIs, so this implementation differs deliberately: AI fields are
configured on their own `complete.ai.field` model and may target any existing
non-translatable field (including `x_` custom fields created by third-party
modules), rather than being property fields created by Studio.

## complete_ai_fields

### Configuration model `complete.ai.field`

- `model_name` / `field_name` — target model and target field; both validated
  against the live registry (`res.partner`, `comment`, `x_*` custom fields...).
  Supported target types: `char`, `text`, `html`, `integer`, `float`,
  `monetary`, `date`, `datetime`, `boolean`, `selection`, `many2one`.
  Translatable, binary, relational-list, reference and system fields are
  rejected.
- `instructions` (the prompt), `prompt_template` and `system_prompt`
  (translatable). Placeholders in the template: `{record_name}`, `{model_name}`,
  `{field_name}`, `{field_label}`, `{instructions}`, `{context}`. The record
  context is always prepended to the user message.
- `context_field_ids` (relation to `ir.model.fields`) or `context_field_names`
  (comma separated) — the context allow-list; empty means all non-required
  character/text fields of the model. Only allowed types are rendered, in
  order, as `Label (name): value` lines, relations by display name, selections
  by label, truncated to `max_context_chars` (default 6000).
- `overwrite_mode`: `fill_empty` (generate only when the target is empty;
  otherwise skip and log `skipped`), `confirm` (single-record action opens the
  wizard; batches skip non-empty records unless Overwrite Existing Values is
  ticked), `overwrite` (always replace).
- `require_permission` (default on) gates generation to the *Use AI Fields*
  group; when off any internal user with read+write on the record can generate.
- `cron_enabled` opts a configuration into the daily scheduled action, which
  only processes `fill_empty` configurations, up to 200 empty records each.
- State fields: `last_result`, `last_status`, `last_error`, `last_run_date`,
  `run_count`, `log_count`.

### Generation pipeline (`_generate_for_record`)

1. `record.check_access("read")` and `check_access("write")`; permission check;
   configuration must apply to the record's model and company.
2. Overwrite policy check (skip before any gateway call when not allowed).
3. Build messages (`system` + `user`) and call
   `complete.ai.gateway.complete_sync(messages, usage="ai_field",
   res_model=..., res_id=...)`. The gateway logs the call in
   `complete.ai.log`; the module never calls OpenRouter or any other provider
   directly and stores no API keys.
4. Parse the answer for the target field type (`ai_field_api.parse_value`):
   strip one markdown code fence; `char` takes the first line and respects
   `field.size`; `text`/`html` keep the text; booleans accept yes/no variants;
   numbers accept thousands separators and comma decimals; dates accept
   `/`,`.`,`-` separators; datetimes accept `T` and timezone suffixes;
   selections resolve key or label; many2one accepts an id, a `{"id": ...}` or
   `{"name": ...}` JSON object, or a unique `_rec_name` match. Any unparseable
   answer raises `ValueError` and is logged as an error without writing.
5. Write the value, write a `complete.ai.field.log` row (`success`, raw output;
   `error`, message; `skipped`), and update the state fields.

Batches run `_generate_for_records`, returning `processed/updated/skipped/errors`
and never raising for an individual record. The `complete.ai.field.wizard`
dialog accepts one record (`res_id`) or a comma-separated list
(`record_ids_text`, capped at 500), an `overwrite` flag, and reports
`result_message` with per-record errors.

### UI

- Menu **AI Fields** (manager group) → **AI Fields**, **Logs**, **Runs**; and a
  system-only entry under Settings → Technical.
- List/form/search views for configuration, log (read-only) and run; the
  configuration form has **Generate for Records** and **Logs** buttons and a
  smart-button counter.
- `ir.ui.view._get_view` injects one `Generate` button per active
  configuration into the target model's form view (`<header>` or `<sheet>`)
  with the configuration id in `context["complete_ai_field_id"]`; models that
  inherit `complete.ai.field.mixin` expose `action_complete_ai_generate`,
  `action_complete_ai_generate_all` and `action_complete_ai_open_wizard`.
  Views themselves are not patched in the database, so removing or
  deactivating a configuration removes its button.

### Permissions

`complete_ai_fields.group_ai_fields_user` (Use AI Fields) reads configurations
and logs and generates values; `group_ai_fields_manager` (Manage AI Fields)
creates/edits configurations; `base.group_system` implies the manager group.
Access rights use the Odoo 20 `ir.access` CSV. Company-shared configurations
(`company_id` empty) apply to all companies.

## complete_ai_mcp

### Endpoint and protocol

`POST /mcp/1` (and `GET`/`DELETE` → 405), `auth="public"`, `csrf=False`,
`save_session=False`. Controller `controllers/mcp.py` checks the enabled
toggle, the `Origin` header, extracts the key from `Authorization: Bearer` or
`X-API-Key`, looks the key up by SHA-256 digest, parses the JSON body, and
delegates to `complete.ai.mcp.handle_request`. Notifications return HTTP 202
with an empty body; requests return HTTP 200 with a JSON-RPC response.
Errors: 400 invalid JSON, 401 missing/invalid key, 403 disabled server or
Origin not allowed; protocol errors inside a response use JSON-RPC codes
(`-32600`, `-32601`, `-32602`, `-32603`). Tool execution errors are
`result.isError = true` with a JSON text block.

`initialize` returns `protocolVersion` (echoing 2024-11-05 / 2025-03-26 /
2025-06-18, default 2025-06-18), `capabilities: {tools: {listChanged: false}}`
and `serverInfo: {name: "complete-ai-mcp", version}`. `tools/list` paginates
20 tools per page with `cursor`/`nextCursor`.

### Allow-list model (`complete.ai.mcp.model`)

One row per exposed model: `model_name`, `allow_read`/`allow_create`/
`allow_update`, `field_names` (comma separated; empty = default of
non-readonly scalar fields), `max_read_limit` (1–100, default 20) and
computed `readable_field_names`, `writable_field_names`, `tool_names`. Read
fields exclude binary, relational lists, references, properties, translatable
target restrictions and password fields; writable fields also exclude readonly
and non-invertible computed fields and the system columns.

### Tools

`search_<slug>`, `read_<slug>`, `create_<slug>`, `update_<slug>` where
`<slug>` is the model name with dots replaced by underscores, generated only
for enabled actions (and write tools only for keys with `allow_write`).
Arguments are validated against the field allow-list:
`search` domain is strictly `[field, operator, value]` leaves plus
`|`, `&`, `!` (no dict conditions, max depth 6, allowed operators list),
`order` is `field [asc|desc]` on allow-listed fields, `fields` is a subset
of the read allow-list, `limit` is clamped by `max_read_limit` and hard cap
100; `create` requires all required writable fields and rejects unknown or
disallowed fields; `update` requires `id` and allowed `values`.
Results: `structuredContent` = `{model, count, records}` (search),
`{model, record}` (read), `{model, id, record}` (create/update); the same JSON
is in `content[0].text`.

### Keys, auth, limits, audit

`complete.ai.mcp.token` stores `token_digest` (SHA-256), `token_hint`, the
plain key only transiently in `new_key` (shown once on create/regenerate),
`user_id` (Run As User), `company_id`, `allow_write`, optional
`allowed_model_ids` (per-key model allow-list; empty = global list),
`rate_limit` (per-key, 0 = global setting), `last_used`, `request_count`.
Tool calls run in an environment bound to `user_id` with
`allowed_company_ids=[company_id]` when the key is company-scoped, so Odoo
record rules and access rights apply. Rate limit: `tools/call` audit rows for
the key in the last minute must be below the limit; exceeding returns an
`isError` tool result and logs `denied`. Settings
(`complete_ai_mcp.enabled`, `complete_ai_mcp.rate_limit`,
`complete_ai_mcp.allowed_origins`) are in General Settings → Complete AI MCP
Server; the server is disabled by default.
`complete.ai.mcp.log` records key, user, method, tool, model, status,
truncated argument/result JSON, duration and remote address; readable only by
`base.group_system` and filtered by company.

## Limitations and non-goals

- No direct OpenRouter call, no API key storage, no LLM provider choice (the
  gateway owns provider/model selection: OpenRouter, DeepSeek V4.1 Flash 1214).
- Image generation is out of scope.
- `complete_ai_fields`: synchronous gateway calls only; no streaming, no async
  `complete.ai.request`, no retry; property fields and many2many/tags targets
  unsupported; HTML answers are stored as-is.
- `complete_ai_mcp`: JSON response mode only (no SSE, no server-initiated
  messages, GET/DELETE 405), no `Mcp-Session-Id` sessions, no batch arrays, no
  resources/prompts/sampling, no delete/unlink tool; no live third-party MCP
  client exercised in tests (HTTP tests send raw JSON-RPC requests).
- `tr.po` translation is deferred to the wave i18n pass (NOT DONE).
- No real LLM call is made in tests; gateway calls are patched.

## Verification

Fresh databases via podman compose (see each module README). Combined command
used for this wave:
`podman compose ... run --rm --no-deps -T odoo odoo -d ee2_aiplat_final -i
complete_ai_fields,complete_ai_mcp --test-tags
/complete_ai_fields,/complete_ai_mcp --stop-after-init`. Result on 2027-01-02:
0 failed, 0 errors of 36 tests (complete_ai_fields 22 incl. 1 install test;
complete_ai_mcp 22 incl. 1 install test; plus the web JS suite 6). `make gate`
(ruff, pytest 781, headers, manifests, sources, provenance, docs links) is green.

