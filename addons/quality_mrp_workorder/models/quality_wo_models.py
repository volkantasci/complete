# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import re
from typing import Any

from odoo import Command, _, api, models
from odoo import fields as of
from odoo.exceptions import ValidationError

_MODEL_MO = "mrp.production"
_MODEL_WO = "mrp.workorder"
_MODEL_WC = "mrp.workcenter"
_MODEL_ALERT = "quality.alert"
_MODEL_TEAM = "quality.alert.team"
_MODEL_POINT = "quality.point"
_MODEL_CHECK = "quality.check"
_MODEL_WIZ = "quality.check.wizard"
_MODEL_PTMPL = "product.template"
_MODEL_PPROD = "product.product"

_NON_QA_STEP_TYPES = (
    "register_production",
    "register_consumed_materials",
    "register_byproducts",
    "print_product_label",
    "print_lot_label",
)
_TAG_STRIP_RE = re.compile(r"<[^>]+>")


def _has_visible_html(value: Any) -> bool:
    if not value:
        return False
    return bool(_TAG_STRIP_RE.sub("", str(value)).strip())


def _active_bom_point_filter() -> list[Any]:
    return [
        "|",
        ("operation_id", "=", False),
        "|",
        ("bom_id", "=", False),
        ("bom_active", "=", True),
    ]


class QualityWoProduction(models.Model):
    _inherit = _MODEL_MO

    check_ids = of.One2many(
        _MODEL_CHECK,
        "production_id",
        domain=[("workorder_id", "=", False)],
        string="Checks",
    )


class QualityWoWorkorder(models.Model):
    _inherit = _MODEL_WO

    quality_state = of.Selection(
        related="current_quality_check_id.quality_state",
        string="Current Step Status",
    )
    test_type = of.Char(
        related="current_quality_check_id.test_type",
        string="Current Step Type",
    )

    def button_quality_alert(self) -> dict[str, Any]:
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Quality Alert"),
            "res_model": _MODEL_ALERT,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
            "context": {
                "default_company_id": self.company_id.id,
                "default_product_id": self.product_id.id,
                "default_workorder_id": self.id,
                "default_production_id": self.production_id.id,
                "default_workcenter_id": self.workcenter_id.id,
                "discard_on_footer_button": True,
            },
        }


class QualityWoAlert(models.Model):
    _inherit = _MODEL_ALERT

    workorder_id = of.Many2one(
        _MODEL_WO,
        string="Work Order",
        check_company=True,
        index=True,
    )
    workcenter_id = of.Many2one(
        _MODEL_WC,
        string="Work Center",
        check_company=True,
        index=True,
    )


class QualityWoProductTemplate(models.Model):
    _inherit = _MODEL_PTMPL

    def _get_product_quality_point_domain(self, variant_ids: list[int]) -> list[Any]:
        base = super()._get_product_quality_point_domain(variant_ids)
        return base + _active_bom_point_filter()

    def action_see_quality_control_points(self) -> dict[str, Any]:
        action = super().action_see_quality_control_points()
        ctx = dict(action.get("context") or {})
        ctx["search_default_quality_points"] = 1
        action["context"] = ctx
        return action

    def action_see_quality_checks(self) -> dict[str, Any]:
        action = super().action_see_quality_checks()
        ctx = dict(action.get("context") or {})
        ctx["search_default_quality_checks"] = 1
        action["context"] = ctx
        return action


class QualityWoProductProduct(models.Model):
    _inherit = _MODEL_PPROD

    def action_see_quality_control_points(self) -> dict[str, Any]:
        self.ensure_one()
        action = self.product_tmpl_id.action_see_quality_control_points()
        action["domain"] = self.product_tmpl_id._get_product_quality_point_domain([self.id])
        ctx = dict(action.get("context") or {})
        ctx["default_product_ids"] = [(6, 0, [self.id])]
        ctx["search_default_quality_points"] = 1
        action["context"] = ctx
        return action

    def action_see_quality_checks(self) -> dict[str, Any]:
        self.ensure_one()
        action = self.product_tmpl_id.action_see_quality_checks()
        action["domain"] = [("product_id", "=", self.id)]
        ctx = dict(action.get("context") or {})
        ctx["search_default_quality_checks"] = 1
        action["context"] = ctx
        return action


class QualityWoPoint(models.Model):
    _inherit = _MODEL_POINT

    bom_active = of.Boolean(
        related="bom_id.active",
        readonly=True,
        store=True,
        string="Active BoM",
    )

    def _get_domain_for_production(self, quality_points_domain: list[Any]) -> list[Any]:
        parent_dom = super()._get_domain_for_production(quality_points_domain)
        return [*parent_dom, ("operation_id", "=", False)]

    @api.constrains("operation_id", "measure_frequency_type")
    def _check_measure_frequency_type(self) -> None:
        for point in self:
            if point.operation_id and point.measure_frequency_type == "on_demand":
                raise ValidationError(
                    _("Work-order routing instructions cannot use 'On-demand' control frequency.")
                )


class QualityWoCheck(models.Model):
    _inherit = _MODEL_CHECK

    operation_id = of.Many2one(
        related="point_id.operation_id",
        readonly=True,
        store=True,
        string="Work Order Operation",
    )
    worksheet_document = of.Binary(
        related="point_id.worksheet_document",
        attachment=True,
        readonly=False,
        store=True,
        string="Worksheet Document",
    )

    def _get_check_result(self) -> str:
        self.ensure_one()
        if self.test_type == "measure" and self.quality_state in ("pass", "fail"):
            amount = f"{self.measure:g}"
            unit = (self.norm_unit or "").strip()
            return f"{amount} {unit}".strip()
        if self.test_type == "register_production" and self.lot_ids:
            return ", ".join(self.lot_ids.mapped("name"))
        if self.quality_state == "pass":
            return str(_("passed"))
        if self.quality_state == "fail":
            return str(_("failed"))
        return ""

    @api.depends("quality_state", "lot_ids", "test_type", "measure", "norm_unit")
    def _compute_result(self) -> None:
        for chk in self:
            chk.result = chk._get_check_result()

    def _stamp_active_operator(self) -> None:
        operator = self._active_operator()
        if operator:
            self.write({"employee_id": operator.id})

    def _next(self) -> dict[str, Any] | bool:
        self.ensure_one()
        if self.workorder_id:
            self.workorder_id._advance_current_check(after_check=self)
        has_feedback = bool(self.warning_message or _has_visible_html(self.failure_message))
        if self.quality_state == "fail" and has_feedback and _MODEL_WIZ in self.env:
            wizard = self.env[_MODEL_WIZ].create(
                {
                    "check_ids": [(6, 0, [self.id])],
                    "current_check_id": self.id,
                    "position_current_check": 1,
                }
            )
            return wizard._open_failure_popup()
        return True

    def do_measure(self) -> dict[str, Any] | bool:
        self.ensure_one()
        if not self.workorder_id:
            return super().do_measure()
        if self._measure_passes():
            self.do_pass()
        else:
            self.do_fail()
        self._stamp_active_operator()
        return self._next()

    def action_pass_and_next(self) -> dict[str, Any] | bool:
        outcome: dict[str, Any] | bool = True
        for chk in self:
            chk.do_pass()
            chk._stamp_active_operator()
            outcome = chk._next()
        return outcome

    def action_fail_and_next(self) -> dict[str, Any] | bool:
        outcome: dict[str, Any] | bool = True
        for chk in self:
            chk.do_fail()
            chk._stamp_active_operator()
            outcome = chk._next()
        return outcome

    def _check_to_unlink(self) -> bool:
        self.ensure_one()
        return bool(self.quality_state == "none" and not self.workorder_id)

    def _update_lot_from_lot_line(self, move_line: Any) -> bool:
        self.ensure_one()
        if move_line and move_line.lot_id:
            self.write({"lot_ids": [Command.link(move_line.lot_id.id)]})
            return True
        return False

    def do_alert(self) -> dict[str, Any]:
        action = super().do_alert()
        alert_id = action.get("res_id") if isinstance(action, dict) else False
        if alert_id and self.workorder_id:
            self.env[_MODEL_ALERT].browse(alert_id).write(
                {
                    "workorder_id": self.workorder_id.id,
                    "workcenter_id": self.workorder_id.workcenter_id.id,
                }
            )
        return action


class QualityWoAlertTeam(models.Model):
    _inherit = _MODEL_TEAM

    def _get_domain_for_check_count(self) -> list[Any]:
        domain = list(super()._get_domain_for_check_count())
        domain.extend(
            [
                ("workorder_id", "=", False),
                "|",
                ("point_id", "=", False),
                ("point_id.operation_id", "=", False),
                ("test_type", "not in", list(_NON_QA_STEP_TYPES)),
            ]
        )
        return domain

    def action_open_quality_check_team(self) -> dict[str, Any]:
        action = super().action_open_quality_check_team()
        ctx = dict(action.get("context") or {})
        ctx["search_default_quality_checks"] = 1
        action["context"] = ctx
        return action
