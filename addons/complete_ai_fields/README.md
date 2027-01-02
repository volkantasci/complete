# Complete AI Fields (`complete_ai_fields`)

Clean-room AI field generator for Odoo 20 Community, built on the self-hosted
`complete_ai_gateway` client (no IAP credits, no direct OpenRouter calls).

An **AI field** is a binding between a record model, an existing field on that
model (for example `res.partner.comment`, or any `x_` custom field), and a
prompt. Generating the field sends the record context and the prompt to the
gateway's `complete_sync` (JSON-RPC `/api/odoo_ai/1/get_completions_sync`),
parses the answer for the target field type, stores it on the record, and
writes an audit row.

## Models

| Model | Purpose |
|---|---|
| `complete.ai.field` | Configuration: target model + target field, prompt instructions, prompt template, system instruction, context field allow-list, context size limit, overwrite policy, required group toggle, scheduled fill toggle, last result/error, run counter |
| `complete.ai.field.log` | Per-generation audit row (user, company, record, status success/error/skipped, raw AI output, error message) |
| `complete.ai.field.run` | Summary of a scheduled-action run (processed, updated, skipped, errors) |
| `complete.ai.field.wizard` | Dialog to generate one field for one record or a comma-separated selection |
| `complete.ai.field.mixin` | Abstract mixin with `action_complete_ai_generate`, `action_complete_ai_generate_all` and `action_complete_ai_open_wizard` for models that want form buttons |

## Behaviour

1. **Configure** an AI field under **AI Fields → AI Fields** (also reachable from
   Settings → Technical → AI Fields for system administrators). Choose the
   target model (e.g. `res.partner`), a non-translatable field, the prompt
   text, optionally the context fields, and the overwrite policy.
2. **Generate**:
   - From a list selection: open the configuration and click **Generate for
     Records**; the wizard processes the selected records.
   - From a form: the module injects one **Generate** button per active
     configuration into the form view of the target model (header or sheet).
     Users without the *Use AI Fields* group only see buttons of configurations
     with *Require AI Fields Group* off. The generic entry point lives on the
     `base` model (`action_complete_ai_generate`), and models that inherit
     `complete.ai.field.mixin` also expose recordset actions for the list view.
     The view cache key includes the active configurations, so activating or
     deactivating a configuration refreshes the button without a cache clear.
   - Automatically: an active daily scheduled action
     **AI Fields: Compute AI fields** fills configured fields that are
     currently empty, for configurations with *Scheduled Fill* enabled and the
     *Fill only when empty* policy.
3. **Review** the result in the configuration form (**Last Result**,
   **Last Error**, **Last Status**, **Generations**) and in **AI Fields → Logs**.

### Overwrite policies

| Policy | Behaviour |
|---|---|
| `fill_empty` | Generate only while the target field is empty; otherwise skip (logged as `skipped`) |
| `confirm` | Ask for confirmation (wizard with **Overwrite Existing Values**) before replacing a stored value; single-record button opens the wizard |
| `overwrite` | Always replace the stored value |

### Supported target field types

`char`, `text`, `html`, `integer`, `float`, `monetary`, `date`, `datetime`,
`boolean`, `selection` and `many2one`. Binary, relation-list, translatable and
system fields are rejected at configuration time. Answers are parsed per type
(code fences stripped, numbers/dates normalised, selection keys or labels
resolved, many2one by id or by `_rec_name`); an unparseable answer is an error
and never writes a partial value.

### Context

Only the configured context fields are sent to the gateway, as
`Label (field_name): value` lines in the order given, truncated to the
configuration's **Context Size Limit** (default 6000 characters). Relational
values are rendered by display name, selection values by label. When no
context fields are configured the default is non-empty, non-required character
and text fields of the model.

## Permissions

- **Use AI Fields** (`complete_ai_fields.group_ai_fields_user`): generate
  values for records the user can edit; read the configurations and the log.
- **Manage AI Fields** (`complete_ai_fields.group_ai_fields_manager`): create
  and edit configurations; read the log. `base.group_system` implies this group.
- The configuration's *Require AI Fields Group* toggle (default on) restricts
  generation to the *Use AI Fields* group; when off, any internal user with
  read+write access to the record can generate.
- Record access is enforced with `check_access("read")` and
  `check_access("write")` on the target record before any gateway call.
- Configurations with a company only apply to records of that company; logs
  and runs are filtered by the user's companies.

## Prompt placeholders

`{record_name}`, `{model_name}`, `{field_name}`, `{field_label}`,
`{instructions}` and `{context}` are replaced in the prompt template;
unknown tokens are left as-is.

## Limitations

- Synchronous only (one gateway call per record); no streaming, no async
  completion via `complete.ai.request`, no retry/back-off, no per-record
  rate limit.
- No HTML sanitisation beyond Odoo's normal field handling; a `html` target
  stores the gateway answer as-is.
- No AI field for property fields (`properties`) or many2many/tags; those
  require Studio-style property support and are out of scope for this module.
- The scheduled action fills at most 200 empty records per configuration and
  day; failures are recorded in `complete.ai.field.run` but not retried.
- The form button injection replaces the whole form arch after rendering; a
  module with a form view lacking `<header>`/`<sheet>` gets no button and must
  inherit the mixin instead.
- Prompts and system instructions are translatable but only the current
  language's value is used.
- No live LLM calls in tests; all gateway calls are mocked.

## Tests

```
podman compose --env-file docker/versions.env --env-file docker/.env -f docker/compose.yaml \
  run --rm --no-deps -T odoo odoo -d <fresh_db> -i complete_ai_fields \
  --test-tags /complete_ai_fields --stop-after-init
```

The suite mocks `complete.ai.gateway.complete_sync` and asserts the messages
sent (system/user roles, context fields, prompt text, target field label),
stored values, overwrite policies, permissions, logging, wizard, cron and view
button injection.
