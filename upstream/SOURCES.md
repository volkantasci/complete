# Sources of ported upstream open-source modules

Each module in this folder is a copy of an open-source module from an upstream repository
outside the OCA (such as LGPL-3.0 localization modules previously shipped in `odoo/odoo`),
kept under its upstream name with its original copyright and licence notices and its authors.
The table gives where each copy comes from and what was changed in it for Odoo 20.

| Module | Upstream repository | Branch | Commit | Day | What changed |
|---|---|---|---|---|---|
| l10n_tr_nilvera | odoo/odoo | master | 09fdbe5fbaf6a2971e0f6be66c9975d586fb1c57 | 2026-11-29 | Preserved LGPL-3 snapshot from `odoo/odoo` prior to commit `b7786f2669` (which moved the module out of Community); added explicit `20.0.1.0.0` version in `__manifest__.py`. |
| l10n_tr_nilvera_einvoice | odoo/odoo | master | 09fdbe5fbaf6a2971e0f6be66c9975d586fb1c57 | 2026-11-29 | Preserved LGPL-3 snapshot from `odoo/odoo` prior to commit `b7786f2669`; set version `20.0.1.1.0` in `__manifest__.py`; set `keep_partner_bank_without_payment_mode = True` in `TestUBLTRCommon` when OCA `account_payment_mode` is installed; matched imported product line by `product_id` in `test_import_invoice_basic_sale_einvoice_discounts` (Odoo 20 `account.move.line._compute_name` leaves `name` empty when `product_id` has no `description_sale`). |
| l10n_tr_nilvera_edispatch | odoo/odoo | master | 09fdbe5fbaf6a2971e0f6be66c9975d586fb1c57 | 2026-11-29 | Preserved LGPL-3 snapshot from `odoo/odoo` prior to commit `b7786f2669`; added explicit `20.0.1.0.0` version in `__manifest__.py`; `_get_related_pickings` returns an empty `stock.picking` recordset instead of `False` when `sale` is not installed so `_has_earchive_despatch_moves` never iterates over `False`; updated `qty_done` to `quantity` in `TestEdispatchUBLTr._create_stock_picking`. |
