# Data Cleaning (merge) (`data_merge`)

Thin compatibility module that provides the public Odoo 20 module name `data_merge`
(**Data Cleaning (merge)**, Enterprise) for the deduplication engine that Complete
implements inside [`data_cleaning`](../data_cleaning/README.md).

## Why a separate module exists

The public Data Cleaning documentation lists three modules: `data_recycle` (base,
Community), `data_cleaning` (field cleaning) and `data_merge` (deduplication), plus
app-specific deduplication modules (`data_merge_crm`, `data_merge_helpdesk`,
`data_merge_project`, `data_merge_utm`, `data_merge_stock_account`). Complete
already implements the complete deduplication engine (models `data_merge.model`,
`data_merge.rule`, `data_merge.group`, `data_merge.record`, merge engine, partner
merge, manual merge, views, menus and crons) inside `data_cleaning`, so this module
does **not** rebuild or duplicate it.

Instead it:

- reserves the public module name `data_merge` so databases and dependency lists that
  name it resolve to Complete's engine;
- auto-installs whenever `data_cleaning` is installed;
- serves as the dependency of the app-specific bridges (`data_merge_crm`,
  `data_merge_helpdesk`, `data_merge_project`, `data_merge_utm`);
- adds no models, views, menus, crons, security or assets of its own.

## License

`AGPL-3.0-only`
