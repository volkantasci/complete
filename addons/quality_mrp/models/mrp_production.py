# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from typing import Any

from odoo import _, api, models
from odoo import fields as of
from odoo.exceptions import UserError

_MODEL_MO = "mrp.production"
_MODEL_QC = "quality.check"
_MODEL_QA = "quality.alert"
_MGR_GROUP = "quality.group_quality_manager"
_MO_CHECK_ACTION_XMLID = "quality_mrp.quality_check_action_mo"


def _is_order_level_check(chk: Any) -> bool:
    """Exclude work-order-scoped steps when evaluating MO-level inspection status."""
    return not getattr(chk, "workorder_id", False)


def _invoked_from_modal_wizard(ctx: dict[str, Any]) -> bool:
    active_model = str(ctx.get("active_model") or "")
    return bool(
        ctx.get("from_wizard")
        or ctx.get("skip_immediate")
        or active_model.endswith(".wizard")
        or "backorder" in active_model
    )


class QualityMrpProduction(models.Model):
    _inherit = _MODEL_MO

    check_ids = of.One2many(_MODEL_QC, "production_id", string="Checks")
    quality_check_todo = of.Boolean(compute="_compute_check", string="Pending Quality Checks")
    quality_check_fail = of.Boolean(compute="_compute_check", string="Failed Quality Checks")
    quality_alert_ids = of.One2many(_MODEL_QA, "production_id", string="Alerts")
    quality_alert_count = of.Integer(
        compute="_compute_quality_alert_count", string="Quality Alert Count"
    )

    @api.depends("check_ids.quality_state")
    def _compute_check(self) -> None:
        for order in self:
            scoped = order.check_ids.filtered(_is_order_level_check)
            states = set(scoped.mapped("quality_state"))
            order.quality_check_todo = "none" in states
            order.quality_check_fail = "fail" in states

    def _compute_quality_alert_count(self) -> None:
        if not self.ids:
            for order in self:
                order.quality_alert_count = 0
            return
        grouped = self.env[_MODEL_QA]._read_group(
            domain=[("production_id", "in", self.ids)],
            groupby=["production_id"],
            aggregates=["__count"],
        )
        counts = {mo.id: total for mo, total in grouped}
        for order in self:
            order.quality_alert_count = counts.get(order.id, 0)

    @api.depends("quality_check_todo")
    def _compute_validate_button_style(self) -> None:
        parent = getattr(super(), "_compute_validate_button_style", None)
        if parent:
            parent()
        if "validate_button_style" not in self._fields:
            return
        for order in self:
            if order.quality_check_todo and order.validate_button_style == "primary":
                order.validate_button_style = "secondary"

    def _check_qc_status(self) -> dict[str, Any] | bool:
        if self.env.user.has_group(_MGR_GROUP):
            return True
        pending_orders = self.filtered("quality_check_todo")
        if not pending_orders:
            return True
        msg = _(
            "Finish every outstanding quality inspection before closing manufacturing "
            "order %(ref)s.",
            ref=", ".join(pending_orders.mapped("display_name")),
        )
        if _invoked_from_modal_wizard(self.env.context):
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "type": "warning",
                    "title": _("Quality Checks Required"),
                    "message": msg,
                    "sticky": False,
                    "next": {"type": "ir.actions.act_window_close"},
                },
            }
        raise UserError(msg)

    def pre_button_mark_done(self) -> Any:
        gate_result = self._check_qc_status()
        if isinstance(gate_result, dict):
            return gate_result
        return super().pre_button_mark_done()

    def check_quality(self) -> Any:
        self.ensure_one()
        pending = self.check_ids.filtered(
            lambda c: _is_order_level_check(c) and c.quality_state == "none"
        )
        if not pending:
            return True
        return pending.action_open_quality_check_wizard()

    def button_quality_alert(self) -> dict[str, Any]:
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Quality Alert"),
            "res_model": _MODEL_QA,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
            "context": {
                "default_company_id": self.company_id.id,
                "default_product_id": self.product_id.id,
                "default_production_id": self.id,
            },
        }

    def open_quality_alert_mo(self) -> dict[str, Any]:
        self.ensure_one()
        alerts = self.quality_alert_ids
        payload: dict[str, Any] = {
            "type": "ir.actions.act_window",
            "name": _("Quality Alerts"),
            "res_model": _MODEL_QA,
            "domain": [("production_id", "=", self.id)],
            "context": {
                "default_company_id": self.company_id.id,
                "default_product_id": self.product_id.id,
                "default_production_id": self.id,
            },
        }
        if len(alerts) == 1:
            payload.update(view_mode="form", views=[(False, "form")], res_id=alerts.id)
        else:
            payload.update(
                view_mode="kanban,list,form",
                views=[(False, "kanban"), (False, "list"), (False, "form")],
            )
        return payload

    def open_quality_check_mo(self) -> dict[str, Any]:
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id(_MO_CHECK_ACTION_XMLID)
        ctx = dict(self.env.context)
        ctx.update(
            {
                "default_company_id": self.company_id.id,
                "default_product_id": self.product_id.id,
                "default_production_id": self.id,
                "active_id": self.id,
                "active_ids": [self.id],
                "active_model": _MODEL_MO,
            }
        )
        action["domain"] = [("production_id", "=", self.id)]
        action["context"] = ctx
        return action

    def action_open_on_demand_quality_check(self) -> dict[str, Any]:
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Quality Check"),
            "res_model": _MODEL_QC,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
            "context": {
                "default_company_id": self.company_id.id,
                "default_product_id": self.product_id.id,
                "default_production_id": self.id,
                "default_measure_on": "product",
            },
        }

    def action_cancel(self) -> Any:
        outcome = super().action_cancel()
        stale_checks = (
            self.sudo()
            .mapped("check_ids")
            .filtered(lambda c: _is_order_level_check(c) and c.quality_state == "none")
        )
        if stale_checks:
            stale_checks.unlink()
        return outcome

    def _action_confirm_mo_backorders(self) -> Any:
        outcome = super()._action_confirm_mo_backorders()
        self.mapped("move_finished_ids")._create_quality_checks_for_mo()
        return outcome
