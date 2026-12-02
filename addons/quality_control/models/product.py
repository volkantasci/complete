# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    quality_control_point_qty = fields.Integer(
        string="Control Points", compute="_calc_product_quality_stats"
    )
    quality_pass_qty = fields.Integer(string="Passed Checks", compute="_calc_product_quality_stats")
    quality_fail_qty = fields.Integer(string="Failed Checks", compute="_calc_product_quality_stats")

    def _calc_product_quality_stats(self):
        pt_model = self.env["quality.point"]
        chk_model = self.env["quality.check"]
        for tmpl in self:
            v_ids = tmpl.product_variant_ids.ids
            if not v_ids:
                tmpl.quality_control_point_qty = 0
                tmpl.quality_pass_qty = 0
                tmpl.quality_fail_qty = 0
                continue
            tmpl.quality_control_point_qty = pt_model.search_count(
                [
                    "|",
                    ("product_ids", "in", v_ids),
                    ("product_category_ids", "parent_of", tmpl.categ_id.id),
                ]
            )
            tmpl.quality_pass_qty = chk_model.search_count(
                [("product_id", "in", v_ids), ("quality_state", "=", "pass")]
            )
            tmpl.quality_fail_qty = chk_model.search_count(
                [("product_id", "in", v_ids), ("quality_state", "=", "fail")]
            )

    def action_see_quality_control_points(self):
        self.ensure_one()
        v_ids = self.product_variant_ids.ids
        return {
            "type": "ir.actions.act_window",
            "name": _("Quality Control Points"),
            "res_model": "quality.point",
            "view_mode": "list,form",
            "domain": [
                "|",
                ("product_ids", "in", v_ids),
                ("product_category_ids", "parent_of", self.categ_id.id),
            ],
            "context": {"default_product_ids": [(6, 0, v_ids)]},
        }

    def action_see_quality_checks(self):
        self.ensure_one()
        v_ids = self.product_variant_ids.ids
        return {
            "type": "ir.actions.act_window",
            "name": _("Quality Checks"),
            "res_model": "quality.check",
            "view_mode": "list,form",
            "domain": [("product_id", "in", v_ids)],
        }
