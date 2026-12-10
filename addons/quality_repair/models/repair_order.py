# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, _, api, models
from odoo import fields as of
from odoo.exceptions import UserError

_REPAIR_MODEL = "repair.order"
_POINT_MODEL = "quality.point"
_CHECK_MODEL = "quality.check"
_ALERT_MODEL = "quality.alert"
_QA_MGR_GROUP = "quality.group_quality_manager"


class QualityRepairOrder(models.Model):
    _inherit = _REPAIR_MODEL

    quality_check_ids = of.One2many(_CHECK_MODEL, "repair_id", string="Quality Checks")
    quality_check_todo = of.Boolean(
        string="Pending Quality Checks",
        compute="_compute_quality_check_counts",
    )
    quality_check_fail = of.Boolean(
        string="Failed Quality Checks",
        compute="_compute_quality_check_counts",
    )
    quality_alert_ids = of.One2many(_ALERT_MODEL, "repair_id", string="Quality Alerts")
    quality_alert_count = of.Integer(
        string="Quality Alert Count",
        compute="_compute_quality_alert_count",
    )

    @api.depends("quality_check_ids.quality_state")
    def _compute_quality_check_counts(self) -> None:
        for order in self:
            states = set(order.quality_check_ids.mapped("quality_state"))
            order.quality_check_todo = "none" in states
            order.quality_check_fail = "fail" in states

    @api.depends("quality_alert_ids")
    def _compute_quality_alert_count(self) -> None:
        for order in self:
            order.quality_alert_count = len(order.quality_alert_ids)

    @api.depends("quality_check_todo")
    def _compute_validate_button_style(self) -> None:
        base_fn = super()._compute_validate_button_style
        base_fn()
        for order in self:
            if order.quality_check_todo and order.validate_button_style == "primary":
                order.validate_button_style = "secondary"

    @api.model_create_multi
    def create(self, vals_list: list[dict]):
        repairs = super().create(vals_list)
        confirmed = repairs.filtered(lambda r: r.state == "confirmed")
        if confirmed:
            confirmed._create_quality_checks_for_repair(("product", "operation"))
        return repairs

    def write(self, vals: dict) -> bool:
        product_changed = "product_id" in vals
        lot_changed = "lot_id" in vals
        res = super().write(vals)
        if product_changed or lot_changed:
            active_repairs = self.filtered(lambda r: r.state == "confirmed")
            for order in active_repairs:
                if product_changed:
                    stale = order.quality_check_ids.filtered(
                        lambda c: c.measure_on == "product" and c.quality_state == "none"
                    )
                    if stale:
                        stale.sudo().unlink()
                    order._create_quality_checks_for_repair(("product",))
                elif lot_changed:
                    lot_cmd = [Command.set(order.lot_id.ids)]
                    targets = order.quality_check_ids.filtered(lambda c: c.measure_on == "product")
                    if targets:
                        targets.sudo().write({"lot_ids": lot_cmd})
        return res

    def _create_quality_checks_for_repair(
        self, measures: tuple[str, ...] = ("product", "operation")
    ):
        point_env = self.env[_POINT_MODEL]
        check_env = self.env[_CHECK_MODEL]
        batch_vals = []
        for order in self:
            if not order.picking_type_id or not order.product_id:
                continue
            dom = point_env._get_domain([order.product_id.id], order.picking_type_id.id)
            dom.extend(
                [
                    ("measure_on", "in", list(measures)),
                    ("company_id", "=", order.company_id.id),
                ]
            )
            points = point_env.sudo().search(dom)
            existing = order.quality_check_ids
            for pt in points:
                if not pt.check_execute_now():
                    continue
                if pt.measure_on == "operation":
                    if existing.filtered(lambda c, p=pt: c.point_id == p):
                        continue
                    vals = pt._prepare_single_check_vals(order.company_id.id)
                else:
                    if not pt._matches_product(order.product_id):
                        continue
                    if existing.filtered(
                        lambda c, p=pt, pr=order.product_id: c.point_id == p and c.product_id == pr
                    ):
                        continue
                    vals = pt._prepare_single_check_vals(
                        order.company_id.id, product=order.product_id
                    )
                    if order.lot_id:
                        vals["lot_ids"] = [Command.set(order.lot_id.ids)]
                vals["repair_id"] = order.id
                if order.partner_id:
                    vals["partner_id"] = order.partner_id.id
                batch_vals.append(vals)
        if batch_vals:
            return check_env.sudo().create(batch_vals)
        return check_env

    def _repair_default_context(self, include_lot: bool = False) -> dict:
        company_pk = self.company_id.id
        ctx = {
            "default_company_id": company_pk,
            "default_product_id": self.product_id.id,
            "default_repair_id": self.id,
        }
        if include_lot:
            ctx["default_lot_ids"] = [Command.set(self.lot_id.ids)]
        return ctx

    def _action_repair_confirm(self):
        parent_confirm = super()._action_repair_confirm
        outcome = parent_confirm()
        self._create_quality_checks_for_repair(("product", "operation"))
        return outcome

    def action_repair_done(self):
        if not self.env.su and not self.env.user.has_group(_QA_MGR_GROUP):
            incomplete = self.filtered("quality_check_todo")
            if incomplete:
                raise UserError(
                    _(
                        "Finish all pending quality inspections before completing repair order %s.",
                        ", ".join(incomplete.mapped("name")),
                    )
                )
        parent_done = super().action_repair_done
        return parent_done()

    def action_repair_cancel(self):
        pending = self.mapped("quality_check_ids").filtered(lambda c: c.quality_state == "none")
        if pending:
            pending.sudo().unlink()
        parent_cancel = super().action_repair_cancel
        return parent_cancel()

    def action_check_quality(self) -> dict | bool:
        self.ensure_one()
        todo_items = self.quality_check_ids.filtered(lambda c: c.quality_state == "none")
        return todo_items.action_open_quality_check_wizard() if todo_items else False

    def action_open_quality_checks(self) -> dict:
        self.ensure_one()
        return {
            "context": self._repair_default_context(),
            "domain": [("repair_id", "=", self.id)],
            "name": _("Quality Checks"),
            "res_model": _CHECK_MODEL,
            "type": "ir.actions.act_window",
            "view_mode": "list,kanban,form,pivot,graph",
        }

    def action_open_quality_alerts(self) -> dict:
        self.ensure_one()
        alerts = self.quality_alert_ids
        payload = {
            "context": self._repair_default_context(),
            "name": _("Quality Alerts"),
            "res_model": _ALERT_MODEL,
            "type": "ir.actions.act_window",
        }
        if len(alerts) == 1:
            payload.update(res_id=alerts.id, view_mode="form")
        else:
            payload.update(domain=[("id", "in", alerts.ids)], view_mode="kanban,list,form")
        return payload

    def button_quality_alert(self) -> dict:
        self.ensure_one()
        return {
            "context": self._repair_default_context(include_lot=True),
            "name": _("Quality Alert"),
            "res_model": _ALERT_MODEL,
            "target": "current",
            "type": "ir.actions.act_window",
            "view_mode": "form",
        }
