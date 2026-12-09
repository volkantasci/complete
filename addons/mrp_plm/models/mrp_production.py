# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.exceptions import UserError


class MrpProduction(models.Model):
    _inherit = "mrp.production"

    eco_ids = fields.One2many("mrp.eco", "production_id", readonly=True, string="ECOs")
    eco_count = fields.Integer(compute="_compute_linked_eco_count", string="Linked ECO Count")
    latest_bom_id = fields.Many2one(
        "mrp.bom", compute="_compute_latest_active_bom", string="Latest Active BoM"
    )

    @api.depends("eco_ids")
    def _compute_linked_eco_count(self):
        for order in self:
            order.eco_count = len(order.eco_ids)

    @api.depends("bom_id", "bom_id.active", "move_raw_ids.bom_line_id.bom_id.active")
    def _compute_latest_active_bom(self):
        for order in self:
            cur_bom = order.bom_id
            if not cur_bom:
                order.latest_bom_id = False
                continue
            if not cur_bom.active:
                successor = cur_bom._get_active_version()
                order.latest_bom_id = successor if (successor and successor != cur_bom) else False
                continue
            stale_kit = any(
                mv.bom_line_id.bom_id
                and not mv.bom_line_id.bom_id.active
                and mv.bom_line_id.bom_id._get_active_version()
                for mv in order.move_raw_ids
            )
            order.latest_bom_id = cur_bom if stale_kit else False

    def action_create_eco(self):
        """Return a pre-populated ECO form window linked to this manufacturing order."""
        self.ensure_one()
        if not self.bom_id:
            raise UserError(
                self.env._("Select a Bill of Materials before generating an ECO from this order.")
            )
        default_type = self.env.ref(
            "mrp_plm.ecotype_product_revision", raise_if_not_found=False
        ) or self.env["mrp.eco.type"].search([], limit=1)
        defaults = {
            "default_product_tmpl_id": self.product_tmpl_id.id,
            "default_bom_id": self.bom_id.id,
            "default_production_id": self.id,
            "default_type_id": default_type.id if default_type else False,
            "default_company_id": self.company_id.id,
        }
        return {
            "type": "ir.actions.act_window",
            "target": "current",
            "name": self.env._("Engineering Change Order"),
            "res_model": "mrp.eco",
            "view_mode": "form",
            "views": [(False, "form")],
            "context": defaults,
        }

    def action_open_eco(self):
        """Open linked ECO directly when singular, otherwise list all ECOs for this MO."""
        self.ensure_one()
        linked = self.eco_ids
        payload = {
            "type": "ir.actions.act_window",
            "target": "current",
            "name": self.env._("Engineering Change Orders"),
            "res_model": "mrp.eco",
            "domain": [("production_id", "=", self.id)],
        }
        if len(linked) == 1:
            payload.update(view_mode="form", views=[(False, "form")], res_id=linked.id)
        else:
            payload.update(
                view_mode="list,kanban,form",
                views=[(False, "list"), (False, "kanban"), (False, "form")],
            )
        return payload

    def action_update_bom(self):
        for order in self:
            if (
                order.state in ("draft", "confirmed")
                and order.latest_bom_id
                and order.latest_bom_id != order.bom_id
            ):
                order._link_bom(order.latest_bom_id)
        return super().action_update_bom()

    def _create_revision_bom(self):
        """Build an inactive draft BoM from this MO scaled by the MO-to-BoM quantity ratio."""
        self.ensure_one()
        origin = self.bom_id
        if not origin:
            raise UserError(
                self.env._("Cannot generate a revision BoM without a baseline BoM on this order.")
            )
        scale = self._get_ratio_between_mo_and_bom_quantities(origin)
        line_cmds, byp_cmds, op_cmds = self._get_bom_values(ratio=scale)
        vals = {
            "active": False,
            "version": origin.version,
            "previous_bom_id": origin.id,
            "product_tmpl_id": origin.product_tmpl_id.id,
            "product_id": origin.product_id.id or False,
            "product_qty": origin.product_qty,
            "uom_id": origin.uom_id.id,
            "code": origin.code or self.env._("Revision from %(mo)s", mo=self.name),
            "type": origin.type,
            "company_id": (origin.company_id or self.company_id).id,
            "ready_to_produce": origin.ready_to_produce,
            "bom_line_ids": line_cmds,
            "byproduct_ids": byp_cmds,
            "operation_ids": op_cmds,
        }
        revision = self.env["mrp.bom"].with_context(plm_skip_rebase=True).create(vals)
        if revision.operation_ids:
            op_lookup = {op.name: op for op in revision.operation_ids}
            for raw_mv, bom_ln in zip(self.move_raw_ids, revision.bom_line_ids, strict=False):
                op_name = raw_mv.operation_id.name if raw_mv.operation_id else False
                if op_name and op_name in op_lookup:
                    bom_ln.with_context(plm_skip_rebase=True).operation_id = op_lookup[op_name]
        return revision
