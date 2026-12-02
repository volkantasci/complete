# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class QualityCheckOnDemand(models.TransientModel):
    _name = "quality.check.on.demand"
    _description = "On-Demand Quality Check Wizard"

    picking_id = fields.Many2one("stock.picking", string="Transfer", required=True)
    product_id = fields.Many2one("product.product", string="Product")
    point_id = fields.Many2one(
        "quality.point",
        string="Control Point",
        required=True,
        domain=[("active", "=", True)],
    )

    def action_confirm(self):
        self.ensure_one()
        pt = self.point_id
        vals = pt._prepare_single_check_vals(self.picking_id.company_id.id, product=self.product_id)
        vals.update(
            {
                "picking_id": self.picking_id.id,
                "partner_id": self.picking_id.partner_id.id,
            }
        )
        chk = self.env["quality.check"].create(vals)
        return chk.action_open_quality_check_wizard()
