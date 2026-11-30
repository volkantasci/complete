# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class StockPickingType(models.Model):
    _inherit = "stock.picking.type"

    prefill_shop_floor_lots = fields.Boolean(
        string="Pre-fill lot/serial numbers",
        default=False,
        help=(
            "Display reserved component lot or serial lines immediately inside Shop Floor "
            "so they can be confirmed in one click."
        ),
    )
    auto_close_production = fields.Boolean(
        string="Close Manufacturing Orders",
        default=True,
        help=(
            "Allow operators to close the entire manufacturing order directly "
            "from Overview cards or the final work order."
        ),
    )

    @api.model
    def action_view_mrp_overview(self):
        """Open Shop Floor directly when only one manufacturing operation type exists."""
        mrp_types = self.search(
            [
                ("code", "=", "mrp_operation"),
                ("company_id", "in", self.env.companies.ids),
            ]
        )
        if len(mrp_types) == 1:
            return self.env["ir.actions.actions"]._for_xml_id("mrp_workorder.action_mrp_display")
        action = self.env["ir.actions.actions"]._for_xml_id("stock.stock_picking_type_action")
        action["name"] = self.env._("Manufacturing Overview")
        action["domain"] = [("code", "=", "mrp_operation")]
        return action
