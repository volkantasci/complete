# EE-1 P1-B — Data Merge parity closure (module surface + app bridges)

Date: 2026-12-31 · Worktree: `wt-ee1-data-merge` (branch `slice/ee1-data-merge`) · Track: original.

## 1. Audit: what already exists vs the real gap

Public source: Odoo 20 documentation, *Data Cleaning*
(<https://www.odoo.com/documentation/20.0/applications/productivity/data_cleaning.html>,
raw `content/applications/productivity/data_cleaning.rst`, accessed 2026-12-31) and
the public Odoo 20 Community source (`odoo-reference/community/odoo-20.0.post20261223`).

The documentation lists the app as modules: `data_recycle` (base, Community),
`data_cleaning` (field cleaning), `data_merge` (**Data Cleaning (merge)**, deduplication),
plus app bridges `data_merge_crm`, `data_merge_helpdesk`, `data_merge_project`,
`data_merge_utm`, `data_merge_stock_account`.

**Complete already implements the whole deduplication engine inside `addons/data_cleaning`**:

| Public feature | Already in `data_cleaning` | Evidence |
| --- | --- | --- |
| Duplicates dashboard, rule sidebar, similarity %, Used In, ID, Is Master | Yes | `data_merge.record` list/search with `searchpanel_default_model_id`, `data_merge_list` view, `used_in` |
| Master election / merge confirmation / Merge Details | Yes | `data_merge.group._elect_master_record`, `get_merge_preview`, `merge_details_dialog`, `merge_multiple_records` |
| Chatter log + link to old record (Project tasks) | Yes | `_log_merge` + `data_merge_main` template renders `/odoo/<model>/<id>` link; `data_merge_merged` on archived source |
| Discard grouping / Discarded filter | Yes | `discard_records`/`undiscard_records`, `active`/`is_discarded` |
| Rules: Model, Domain, Duplicate Removal archive/delete, Merge Mode manual/automatic, Notify Users, Similarity Threshold, Active | Yes | `data_merge.model` fields + `DmModel` view (Suggestion Threshold label = similarity_threshold) |
| Unique ID Field lines, Exact / Case-Accent Insensitive match | Yes | `data_merge.rule` (`match_mode` exact/accent via `unaccent`) |
| Cross-Company | Yes | `mix_by_company` + `company_scoped` clustering |
| Daily cron "Data Merge: Find Duplicate Records" | Yes | `ir_cron_find_duplicates` (plus cleanup/field-cleaning crons) |
| Manual Deduplicate button + Duplicates smart button | Yes | rule form header `Deduplicate` + `records_to_merge_count` stat button |
| Partner merge / manual contextual Merge | Yes | `res.partner._merge_method` (native partner wizard), `ir.model.action_merge_contextual_enable` |

**Real gaps found (module surface, not engine):**

1. No `data_merge` module name (the public module name did not resolve; the engine lived only in `data_cleaning`).
2. No app bridges: `crm.lead`, `helpdesk.ticket`, `project.task`, `utm.source/medium/campaign` had no seeded deduplication rules and no CRM-native merge delegation.
3. `crm.lead` merge through the generic engine would not use CRM's native `_merge_opportunity` (description concatenation, tags/followers, merge summary).
4. `data_merge_stock_account` (inventory valuation warning) not implemented — reported NOT DONE.

## 2. Closure design (thin bridges over the existing engine)

- **`data_merge`** — thin compatibility module (`depends: data_cleaning`, `auto_install: True`):
  reserves the public module name, adds no models/views/menus/crons/assets, serves as the
  dependency of the app bridges. Decision: a separate module is justified because the public
  docs, databases and bridge dependency lists name `data_merge`; it adds zero duplicate code.
- **`data_merge_crm`** — seeds **CRM Lead / Opportunity** rule (`email_from` accent,
  `phone` exact, `name` accent; similarity threshold 0 because leads have few char fields),
  elects the master with CRM's `_sort_by_confidence_level`, and delegates the merge to CRM's
  native `crm.lead._merge_opportunity` (chunked by 4 for non-superusers to respect the
  wizard's batch limit). Contextual **Merge** action and Duplicates dashboard work through
  the engine's existing `action_deduplicates`/`action_validate_merge` path.
- **`data_merge_helpdesk`** — seeds **Helpdesk Ticket** rule (`partner_email`, `partner_phone`,
  `name`); merges via the generic engine (FKs, attachments, followers, messages to master,
  chatter log with source link, archive duplicates).
- **`data_merge_project`** — seeds **Project Task** rule (`name`); generic merge; master
  chatter contains the link to the archived old task.
- **`data_merge_utm`** — seeds **UTM Source**, **UTM Medium**, **UTM Campaign** rules (`name`).
  `utm.source`/`utm.medium`/`utm.campaign` names are unique per model; look-alike
  duplicates (case/accent) are found by the accent rule when `unaccent` exists.

All seed hooks are idempotent (`_ensure_xml_record`, XML IDs under each bridge module) and use
`accent` only when PostgreSQL `unaccent` is available.

## 3. Modules delivered

| Module | Type | Depends | Auto-install | Tests |
| --- | --- | --- | --- | --- |
| `data_merge` | compatibility | `data_cleaning` | true | `addons/data_merge/tests` |
| `data_merge_crm` | app bridge | `data_merge`, `crm` | true | `addons/data_merge_crm/tests` |
| `data_merge_helpdesk` | app bridge | `data_merge`, `helpdesk` | true | `addons/data_merge_helpdesk/tests` |
| `data_merge_project` | app bridge | `data_merge`, `project` | true | `addons/data_merge_project/tests` |
| `data_merge_utm` | app bridge | `data_merge`, `utm` | true | `addons/data_merge_utm/tests` |

`data_cleaning` itself is unchanged (no compatibility edit was needed).

## 4. Not done

- `data_merge_stock_account` (warning when merging products/accounts affects inventory
  valuation, if Inventory is installed): NOT DONE in this time-box; needs a product/account
  merge warning hook on the generic engine.
- `i18n/tr.po` for new modules: NOT DONE (post_init_hook strings are only in hooks; full
  POT extraction from a scratch DB was out of the time-box). No new English UI strings other
  than rule/model names seeded as data.
- Orphaned Python source files and DB test evidence are recorded in the implementer report.
