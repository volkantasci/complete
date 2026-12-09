# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.tools.safe_eval import safe_eval


class QcWsQualityCheck(models.Model):
    _inherit = "quality.check"

    worksheet_template_id = fields.Many2one(
        comodel_name="worksheet.template",
        string="Quality Template",
        compute="_compute_worksheet_template_id",
        precompute=True,
        store=True,
        readonly=False,
        index=True,
        domain=(
            "[('res_model', '=', 'quality.check'), "
            "'|', ('company_id', '=', False), ('company_id', '=', company_id)]"
        ),
    )
    worksheet_properties = fields.Properties(
        string="Worksheet Properties",
        definition="worksheet_template_id.worksheet_properties_definition",
        copy=True,
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        related="worksheet_template_id.currency_id",
        string="Currency",
    )

    @api.depends(
        "point_id", "point_id.worksheet_template_id", "test_type_id", "test_type_id.technical_name"
    )
    def _compute_worksheet_template_id(self):
        for chk in self:
            kind = chk.test_type_id.technical_name
            if chk.point_id and kind == "worksheet":
                chk.worksheet_template_id = chk.point_id.worksheet_template_id
            elif kind != "worksheet":
                chk.worksheet_template_id = False

    @api.onchange("point_id")
    def _onchange_point_id(self):
        super()._onchange_point_id()
        if self.point_id and self.point_id.test_type == "worksheet":
            self.worksheet_template_id = self.point_id.worksheet_template_id
        else:
            self.worksheet_template_id = False

    @api.model_create_multi
    def create(self, vals_list):
        point_model = self.env["quality.point"]
        for vals in vals_list:
            if vals.get("point_id") and "worksheet_template_id" not in vals:
                point = point_model.browse(vals["point_id"])
                if point.test_type == "worksheet" and point.worksheet_template_id:
                    vals["worksheet_template_id"] = point.worksheet_template_id.id
        return super().create(vals_list)

    def _is_pass_fail_applicable(self):
        if self.test_type == "worksheet":
            return True
        parent_fn = getattr(super(), "_is_pass_fail_applicable", None)
        return parent_fn() if parent_fn else False

    def _compose_modal_caption(self):
        self.ensure_one()
        heading = self.title or self.point_id.title or self.name or _("Quality Worksheet")
        details = []
        if self.product_id:
            details.append(self.product_id.display_name)
        if self.qty_line:
            uom = getattr(self.product_id, "uom_id", False)
            uom_label = f" {uom.name}" if uom else ""
            qty_str = f"{self.qty_line:g}{uom_label}"
            details.append(qty_str)
        if not details:
            return heading
        return f"{heading} : {' - '.join(details)}"

    def _get_backing_wizard(self):
        wiz_id = self.env.context.get("quality_wizard_id")
        if not wiz_id or "quality.check.wizard" not in self.env:
            return self.env["quality.check.wizard"] if "quality.check.wizard" in self.env else False
        return self.env["quality.check.wizard"].browse(wiz_id).exists()

    def _open_worksheet_with_wizard(self, wizard, from_failure=False):
        self.ensure_one()
        ctx = {
            **self.env.context,
            "quality_wizard_id": wizard.id,
            "default_check_ids": wizard.check_ids.ids,
            "default_current_check_id": self.id,
            "position_current_check": wizard.position_current_check,
            "nb_checks": wizard.nb_checks,
            "is_last_check": wizard.is_last_check,
            "from_failure_form": bool(from_failure),
        }
        return self.with_context(ctx).action_quality_worksheet()

    def action_open_quality_check_wizard(self):
        pending = self.filtered(lambda c: c.quality_state == "none") or self
        if pending and "quality.check.wizard" in self.env and pending[0].test_type == "worksheet":
            wizard = self.env["quality.check.wizard"].create(
                {
                    "check_ids": [(6, 0, pending.ids)],
                    "current_check_id": pending[0].id,
                    "position_current_check": 1,
                }
            )
            return pending[0]._open_worksheet_with_wizard(
                wizard,
                from_failure=bool(self.env.context.get("from_failure_form")),
            )
        return super().action_open_quality_check_wizard()

    def action_quality_worksheet(self):
        self.ensure_one()
        view = self.env.ref("quality_control_worksheet.quality_check_view_form_validate_worksheet")
        return {
            "type": "ir.actions.act_window",
            "name": self._compose_modal_caption(),
            "res_model": "quality.check",
            "res_id": self.id,
            "view_mode": "form",
            "views": [(view.id, "form")],
            "target": "new",
            "context": dict(self.env.context),
        }

    def _evaluate_success_conditions(self):
        self.ensure_one()
        expr = (self.point_id.worksheet_success_conditions or "").strip()
        if not expr or expr == "[]":
            return True
        parsed = safe_eval(expr, {"context": dict(self.env.context)})
        if not parsed:
            return True
        self.flush_recordset(["worksheet_properties"])
        combined = Domain.AND([Domain("id", "=", self.id), Domain(parsed)])
        return bool(self.env["quality.check"].sudo().search_count(combined))

    def action_worksheet_check(self):
        self.ensure_one()
        if not self.worksheet_template_id:
            raise UserError(
                _("Please select and fill out a worksheet before validating this check.")
            )
        succeeded = self._evaluate_success_conditions()
        wizard = self._get_backing_wizard()
        if wizard:
            wizard.current_check_id = self
            return wizard.do_pass() if succeeded else wizard.do_fail()
        if succeeded:
            self.do_pass()
        else:
            self.do_fail()
        return True

    def action_worksheet_discard(self):
        self.ensure_one()
        wizard = self._get_backing_wizard()
        if wizard and self.env.context.get("from_failure_form"):
            return wizard._open_failure_popup()
        return {"type": "ir.actions.act_window_close"}

    def action_generate_next_window(self):
        self.ensure_one()
        wizard = self._get_backing_wizard()
        return (
            wizard.action_generate_next_window()
            if wizard
            else {"type": "ir.actions.act_window_close"}
        )

    def action_generate_previous_window(self):
        self.ensure_one()
        wizard = self._get_backing_wizard()
        return (
            wizard.action_generate_previous_window()
            if wizard
            else {"type": "ir.actions.act_window_close"}
        )

    def _get_props_formatted(self):
        self.ensure_one()
        if not self.worksheet_template_id:
            return []
        return self.worksheet_template_id._read_formatted_properties(self)
