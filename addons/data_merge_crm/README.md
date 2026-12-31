# CRM Deduplication (`data_merge_crm`)

Auto-installed bridge (`depends: data_merge, crm`) that enables Complete's Data
Cleaning deduplication engine on **CRM leads and opportunities** (`crm.lead`).

## What it does

- Seeds a deduplication rule **CRM Lead / Opportunity** (`crm.lead`) with Unique ID
  Field lines on `Email From`, `Phone`, and `Name` (case/accent-insensitive when
  PostgreSQL `unaccent` is available, exact otherwise).
- Elects the master record with CRM's own confidence ordering
  (`_sort_by_confidence_level`), so the merge head is the same record the CRM merge
  wizard would keep.
- Delegates the actual merge to **CRM's native merge**
  (`crm.lead._merge_opportunity`): descriptions are concatenated, tags, followers,
  attachments and messages move to the master, the CRM merge summary is posted in
  the master's chatter and the duplicate leads are unlinked.

## License

`AGPL-3.0-only`
