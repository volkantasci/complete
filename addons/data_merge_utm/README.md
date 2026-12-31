# UTM Deduplication (`data_merge_utm`)

Auto-installed bridge (`depends: data_merge, utm`) that enables Complete's Data
Cleaning deduplication engine for the **UTM Tracker** models: `utm.source`,
`utm.medium` and `utm.campaign`.

## What it does

- Seeds three deduplication rules (**UTM Source**, **UTM Medium**, **UTM Campaign**)
  matched on `Name` (case/accent-insensitive when PostgreSQL `unaccent` is available,
  exact otherwise).
- Makes the three models available to the Duplicates dashboard, the **Deduplicate**
  button and the contextual **Merge** action (`data_merge.record.action_deduplicates`).
- Merges duplicate UTM records with the generic engine: references move to the master
  record, the master chatter logs the merge, and duplicate records are archived.
  `utm.source`/media/campaign names are unique per model; look-alike duplicates that
  differ only by case or accent are found by the accent-insensitive rule.

## License

`AGPL-3.0-only`
