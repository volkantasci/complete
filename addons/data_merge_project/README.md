# Project Merge action (`data_merge_project`)

Auto-installed bridge (`depends: data_merge, project`) that enables Complete's Data
Cleaning deduplication engine for **Project tasks** (`project.task`).

## What it does

- Seeds a deduplication rule **Project Task** (`project.task`) matched on `Name`
  (case/accent-insensitive when PostgreSQL `unaccent` is available, exact otherwise).
- Makes `project.task` available to the Duplicates dashboard, the **Deduplicate**
  button and the contextual **Merge** action (`data_merge.record.action_deduplicates`).
- Merges duplicate tasks with the generic engine: incoming relations, attachments,
  followers and messages move to the master, the master chatter logs each merged entry
  with a link to the archived old task (as documented for Project tasks in the public
  Data Cleaning docs), and the duplicate task is archived.

## License

`AGPL-3.0-only`
