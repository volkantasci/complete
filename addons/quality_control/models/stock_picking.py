# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class StockPicking(models.Model):
    _inherit = "stock.picking"

    quality_check_ids = fields.One2many("quality.check", "picking_id", string="Quality Checks")
    quality_check_todo = fields.Boolean(
        string="Pending Quality Checks", compute="_calc_quality_flags"
    )
    quality_check_fail = fields.Boolean(
        string="Failed Quality Checks", compute="_calc_quality_flags"
    )
    quality_alert_ids = fields.One2many("quality.alert", "picking_id", string="Quality Alerts")
    quality_alert_count = fields.Integer(
        string="Quality Alert Count", compute="_calc_quality_alert_count"
    )

    @api.depends("quality_check_ids.quality_state")
    def _calc_quality_flags(self):
        for pick in self:
            states = set(pick.quality_check_ids.mapped("quality_state"))
            pick.quality_check_todo = "none" in states
            pick.quality_check_fail = "fail" in states

    @api.depends("quality_alert_ids")
    def _calc_quality_alert_count(self):
        for pick in self:
            pick.quality_alert_count = len(pick.quality_alert_ids)

    @api.depends("quality_check_todo")
    def _compute_validate_button_style(self):
        super()._compute_validate_button_style()
        for pick in self:
            if pick.quality_check_todo and pick.validate_button_style == "primary":
                pick.validate_button_style = "secondary"

    def _get_quality_checks_to_do(self):
        """Pending checks of this transfer only (its own checkable products)."""
        self.ensure_one()
        return self.quality_check_ids.filtered(lambda c: c.quality_state == "none")

    def check_quality(self):
        self.ensure_one()
        pending = self._get_quality_checks_to_do()
        if pending:
            return pending.action_open_quality_check_wizard()
        if self.env.context.get("barcode_view"):
            return True
        return self.action_open_quality_check_picking()

    def button_validate(self):
        if not self.env.user.has_group("quality.group_quality_manager"):
            blocked = self.filtered("quality_check_todo")
            if blocked:
                if self.env.context.get("barcode_view") or self.env.context.get(
                    "from_stock_barcode"
                ):
                    missing = blocked.mapped("move_line_ids").filtered(
                        lambda ml: ml.picked
                        and ml.quantity > 0
                        and ml.product_id.tracking in ("lot", "serial")
                        and not ml.lot_id
                        and not ml.lot_name
                    )
                    if missing:
                        names = ", ".join(sorted(set(missing.mapped("product_id.display_name"))))
                        raise UserError(
                            _(
                                "Assign a lot or serial number before inspecting "
                                "or validating: %s.",
                                names,
                            )
                        )
                    return blocked[0].with_context(barcode_view=True).check_quality()
                raise UserError(
                    _(
                        "Complete all pending Quality Checks before validating transfer %s.",
                        ", ".join(blocked.mapped("name")),
                    )
                )
        return super().button_validate()

    def action_open_quality_check_picking(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Quality Checks"),
            "res_model": "quality.check",
            "view_mode": "list,form",
            "domain": [("picking_id", "=", self.id)],
            "context": {
                "default_picking_id": self.id,
                "default_company_id": self.company_id.id,
            },
        }

    def button_quality_alert(self):
        self.ensure_one()
        team = self.env["quality.alert.team"]._get_quality_team(self.company_id.id)
        return {
            "type": "ir.actions.act_window",
            "name": _("Quality Alert"),
            "res_model": "quality.alert",
            "view_mode": "form",
            "target": "current",
            "context": {
                "default_picking_id": self.id,
                "default_partner_id": self.partner_id.id,
                "default_company_id": self.company_id.id,
                "default_team_id": team.id,
                "default_product_id": self.move_ids[:1].product_id.id,
            },
        }

    def action_see_quality_alerts(self):
        self.ensure_one()
        if len(self.quality_alert_ids) == 1:
            return {
                "type": "ir.actions.act_window",
                "name": _("Quality Alert"),
                "res_model": "quality.alert",
                "res_id": self.quality_alert_ids.id,
                "view_mode": "form",
            }
        return {
            "type": "ir.actions.act_window",
            "name": _("Quality Alerts"),
            "res_model": "quality.alert",
            "view_mode": "kanban,list,form",
            "domain": [("picking_id", "=", self.id)],
            "context": {"default_picking_id": self.id},
        }

    def action_open_on_demand_quality_check(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Create On-Demand Quality Check"),
            "res_model": "quality.check.on.demand",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_picking_id": self.id,
                "default_product_id": self.move_ids[:1].product_id.id,
            },
        }


class StockPickingBatch(models.Model):
    _inherit = "stock.picking.batch"

    quality_check_todo = fields.Boolean(
        string="Pending Quality Checks",
        compute="_calc_batch_quality_todo",
    )

    @api.depends("picking_ids.quality_check_ids.quality_state")
    def _calc_batch_quality_todo(self):
        for batch in self:
            batch.quality_check_todo = any(batch.picking_ids.mapped("quality_check_todo"))

    def _get_quality_checks_to_do(self):
        """Pending checks of the batch, each picking evaluated for itself only."""
        self.ensure_one()
        checks = self.env["quality.check"]
        for picking in self.picking_ids:
            checks |= picking._get_quality_checks_to_do()
        return checks

    def action_open_quality_check_wizard(self):
        self.ensure_one()
        pending = self._get_quality_checks_to_do()
        if pending:
            return pending.action_open_quality_check_wizard()
        return True
