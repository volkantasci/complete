# Helpdesk Merge action (`data_merge_helpdesk`)

Auto-installed bridge (`depends: data_merge, helpdesk`) that enables Complete's Data
Cleaning deduplication engine for **Helpdesk tickets** (`helpdesk.ticket`).

## What it does

- Seeds a deduplication rule **Helpdesk Ticket** (`helpdesk.ticket`) with Unique ID
  Field lines on `Customer Email` (`partner_email`), `Phone` (`partner_phone`) and
  `Subject` (`name`), matched case/accent-insensitively when PostgreSQL `unaccent`
  is available (exact otherwise).
- Makes `helpdesk.ticket` available to the Duplicates dashboard, the **Deduplicate**
  button and the contextual **Merge** action (`data_merge.record.action_deduplicates`).
- Merges duplicate tickets with the generic engine: incoming foreign keys, attachments,
  followers and messages move to the master, the master chatter logs the merged entries
  with a link to the archived source ticket, and the duplicates are archived.

## License

`AGPL-3.0-only`
