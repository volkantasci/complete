# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, models
from odoo.exceptions import UserError


class DataMergeGroupStockAccount(models.Model):
    _inherit = "data_merge.group"

    def _dm_stock_account_affected(self):
        """Models whose merge can change the inventory valuation reports."""
        self.ensure_one()
        return self.res_model_name in ("product.product", "product.template")

    def _dm_stock_account_valuation_warning(self):
        """Return the warning message or False when the merge is safe."""
        self.ensure_one()
        if not self._dm_stock_account_affected():
            return False
        target = self.env[self.res_model_name].with_context(active_test=False)
        if "categ_id" not in target._fields:
            return False
        res_ids = self.record_ids.filtered(lambda r: not r.is_discarded).mapped("res_id")
        if len(res_ids) < 2:
            return False
        products = target.browse(res_ids).exists()
        if len(products) < 2:
            return False
        categories = products.mapped("categ_id")
        if len(categories) > 1:
            return _(
                "Merging these products will move stock moves and valuation layers from "
                "different product categories; the inventory valuation (FIFO/AVCO layers and "
                "the stock valuation account) may be affected. Continue?"
            )
        quants = self.env["stock.quant"].sudo().search([("product_id", "in", products.ids)])
        if quants:
            return _(
                "Merging these products will combine their stock on hand and valuation "
                "layers; the inventory valuation may change. Continue?"
            )
        if any(products.mapped("qty_available")):
            return _(
                "Merging these products will combine their on-hand quantity and cost; the "
                "inventory valuation may change. Continue?"
            )
        return False

    def merge_records(self, records=None):
        """Block merges that may affect inventory valuation until the user confirms."""
        for grp in self:
            warning = grp._dm_stock_account_valuation_warning()
            if warning and not self.env.context.get("dm_stock_account_confirmed"):
                if not self.env.context.get("automatic_merge"):
                    raise UserError(warning)
        return super().merge_records(records=records)

    def merge_multiple_records(self, group_records):
        """Check the same valuation guard for batch merges from the queue."""
        for gid_key in (group_records or {}):
            grp = self.browse(int(gid_key)).exists()
            if grp and not self.env.context.get("dm_stock_account_confirmed"):
                if not self.env.context.get("automatic_merge"):
                    warning = grp._dm_stock_account_valuation_warning()
                    if warning:
                        raise UserError(warning)
        return super().merge_multiple_records(group_records)
