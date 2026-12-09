# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.exceptions import UserError


class MrpProduction(models.Model):
    _inherit = "mrp.production"

    eco_ids = fields.One2many(
        comodel_name="mrp.eco",
        inverse_name="production_id",
        string="ECOs",
        readonly=True,
    )
    eco_count = fields.Integer(
        string="ECO Count",
        compute="_compute_eco_count",
    )
    latest_bom_id = fields.Many2one(
        comodel_name="mrp.bom",
        string="Latest Active BoM",
        compute="_compute_latest_bom_id",
    )

    @api.depends("eco_ids")
    def _compute_eco_count(self):
        for mo in self:
            mo.eco_count = len(mo.eco_ids)

    @api.depends("bom_id", "bom_id.active", "move_raw_ids.bom_line_id.bom_id.active")
    def _compute_latest_bom_id(self):
        for mo in self:
            if not mo.bom_id:
                mo.latest_bom_id = False
                continue
            if not mo.bom_id.active:
                newer = mo.bom_id._get_active_version()
                mo.latest_bom_id = newer if newer and newer != mo.bom_id else False
                continue
            has_archived_kit = any(
                move.bom_line_id
                and move.bom_line_id.bom_id
                and not move.bom_line_id.bom_id.active
                and move.bom_line_id.bom_id._get_active_version()
                for move in mo.move_raw_ids
            )
            mo.latest_bom_id = mo.bom_id if has_archived_kit else False

    def action_create_eco(self):
        self.ensure_one()
        if not self.bom_id:
            raise UserError(
                self.env._(
                    "Cannot create an ECO: this Manufacturing Order has no Bill of Materials."
                )
            )
        eco_type = self.env.ref(
            "mrp_plm.ecotype_product_revision", raise_if_not_found=False
        ) or self.env["mrp.eco.type"].search([], limit=1)
        return {
            "name": self.env._("Engineering Change Order"),
            "type": "ir.actions.act_window",
            "res_model": "mrp.eco",
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
            "context": {
                "default_product_tmpl_id": self.product_tmpl_id.id,
                "default_bom_id": self.bom_id.id,
                "default_production_id": self.id,
                "default_type_id": eco_type.id if eco_type else False,
                "default_company_id": self.company_id.id,
            },
        }

    def action_open_eco(self):
        self.ensure_one()
        action = {
            "name": self.env._("Engineering Change Orders"),
            "type": "ir.actions.act_window",
            "res_model": "mrp.eco",
            "domain": [("production_id", "=", self.id)],
            "target": "current",
        }
        if len(self.eco_ids) == 1:
            action.update(
                {
                    "view_mode": "form",
                    "views": [(False, "form")],
                    "res_id": self.eco_ids.id,
                }
            )
        else:
            action.update(
                {
                    "view_mode": "list,kanban,form",
                    "views": [(False, "list"), (False, "kanban"), (False, "form")],
                }
            )
        return action

    def action_update_bom(self):
        for production in self:
            if (
                production.state in ("draft", "confirmed")
                and production.latest_bom_id
                and production.latest_bom_id != production.bom_id
            ):
                production._link_bom(production.latest_bom_id)
        return super().action_update_bom()

    def _create_revision_bom(self):
        self.ensure_one()
        base_bom = self.bom_id
        if not base_bom:
            raise UserError(
                self.env._(
                    "Cannot build a revision BoM: Manufacturing Order has no Bill of Materials."
                )
            )
        ratio = self._get_ratio_between_mo_and_bom_quantities(base_bom)
        bom_line_cmds, byproduct_cmds, operation_cmds = self._get_bom_values(ratio=ratio)
        draft_bom = self.env["mrp.bom"].with_context(plm_skip_rebase=True).create(
            {
                "product_tmpl_id": base_bom.product_tmpl_id.id,
                "product_id": base_bom.product_id.id or False,
                "product_qty": base_bom.product_qty,
                "uom_id": base_bom.uom_id.id,
                "code": base_bom.code or self.env._("Revision from %(mo)s", mo=self.name),
                "type": base_bom.type,
                "company_id": (base_bom.company_id or self.company_id).id,
                "ready_to_produce": base_bom.ready_to_produce,
                "version": base_bom.version,
                "previous_bom_id": base_bom.id,
                "active": False,
                "bom_line_ids": bom_line_cmds,
                "byproduct_ids": byproduct_cmds,
                "operation_ids": operation_cmds,
            }
        )
        if draft_bom.operation_ids:
            op_by_name = {op.name: op for op in draft_bom.operation_ids}
            for move_raw, line in zip(
                self.move_raw_ids, draft_bom.bom_line_ids, strict=False
            ):
                if move_raw.operation_id and move_raw.operation_id.name in op_by_name:
                    line.with_context(plm_skip_rebase=True).operation_id = op_by_name[
                        move_raw.operation_id.name
                    ]
        return draft_bom
