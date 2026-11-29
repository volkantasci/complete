# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class MrpBom(models.Model):
    _inherit = "mrp.bom"

    revision_number = fields.Integer(
        string="Revision",
        default=1,
        copy=False,
    )
    plm_change_ids = fields.One2many(
        comodel_name="complete.plm.change",
        inverse_name="source_bom_id",
        string="Engineering Changes",
    )
    plm_change_count = fields.Integer(
        string="ECO Count",
        compute="_compute_plm_change_count",
    )

    @api.depends("plm_change_ids")
    def _compute_plm_change_count(self):
        for bom in self:
            bom.plm_change_count = len(bom.plm_change_ids)

    def action_view_plm_changes(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Engineering Changes"),
            "res_model": "complete.plm.change",
            "view_mode": "list,kanban,form",
            "domain": [
                "|",
                ("source_bom_id", "=", self.id),
                ("draft_bom_id", "=", self.id),
            ],
            "context": {
                "default_product_tmpl_id": self.product_tmpl_id.id,
                "default_source_bom_id": self.id,
            },
        }
