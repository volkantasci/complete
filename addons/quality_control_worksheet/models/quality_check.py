# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.tools.safe_eval import safe_eval

QC_TEMPLATE_MODEL = "worksheet.template"
QC_TEMPLATE_DEF = "worksheet_template_id.worksheet_properties_definition"
QC_TEMPLATE_DOMAIN = (
    "[('res_model', '=', 'quality.check'), "
    "'|', ('company_id', '=', False), ('company_id', '=', company_id)]"
)
QC_CLOSE_MODAL = {"type": "ir.actions.act_window_close"}
QC_TPL_DEPS = (
    "point_id",
    "point_id.worksheet_template_id",
    "test_type_id",
    "test_type_id.technical_name",
)
QC_VALIDATE_VIEW_XMLID = "quality_control_worksheet.quality_check_view_form_validate_worksheet"
WIZARD_MODEL = "quality.check.wizard"


def _format_check_caption(chk):
    title = chk.title or chk.point_id.title or chk.name or _("Quality Worksheet")
    segments = []
    if chk.product_id:
        segments.append(chk.product_id.display_name)
    if chk.qty_line:
        uom = getattr(chk.product_id, "uom_id", False)
        unit_txt = f" {uom.name}" if uom else ""
        segments.append(f"{chk.qty_line:g}{unit_txt}")
    return f"{title} : {' - '.join(segments)}" if segments else title


def _build_wizard_ctx(base_ctx, wizard, chk, from_failure):
    return {
        **base_ctx,
        "quality_wizard_id": wizard.id,
        "default_check_ids": wizard.check_ids.ids,
        "default_current_check_id": chk.id,
        "position_current_check": wizard.position_current_check,
        "nb_checks": wizard.nb_checks,
        "is_last_check": wizard.is_last_check,
        "from_failure_form": bool(from_failure),
    }


def _domain_matches_check(chk, expr):
    cleaned = (expr or "").strip()
    if not cleaned or cleaned == "[]":
        return True
    parsed = safe_eval(cleaned, {"context": dict(chk.env.context)})
    if not parsed:
        return True
    chk.flush_recordset(["worksheet_properties"])
    predicate = Domain.AND([Domain("id", "=", chk.id), Domain(parsed)])
    return bool(chk.env["quality.check"].sudo().search_count(predicate))


class QcWsQualityCheck(models.Model):
    _inherit = "quality.check"

    worksheet_template_id = fields.Many2one(
        QC_TEMPLATE_MODEL,
        "Quality Template",
        compute="_compute_worksheet_template_id",
        domain=QC_TEMPLATE_DOMAIN,
        index=True,
        precompute=True,
        readonly=False,
        store=True,
    )
    worksheet_properties = fields.Properties(
        "Worksheet Properties", copy=True, definition=QC_TEMPLATE_DEF
    )
    currency_id = fields.Many2one(
        "res.currency", "Currency", related="worksheet_template_id.currency_id"
    )

    @api.depends(*QC_TPL_DEPS)
    def _compute_worksheet_template_id(self):
        for chk in self:
            is_ws = chk.test_type_id.technical_name == "worksheet"
            if is_ws and chk.point_id:
                chk.worksheet_template_id = chk.point_id.worksheet_template_id
            elif not is_ws:
                chk.worksheet_template_id = False

    @api.onchange("point_id")
    def _onchange_point_id(self):
        super()._onchange_point_id()
        pt = self.point_id
        self.worksheet_template_id = (
            pt.worksheet_template_id if (pt and pt.test_type == "worksheet") else False
        )

    @api.model_create_multi
    def create(self, vals_list):
        points = self.env["quality.point"]
        for payload in vals_list:
            pid = payload.get("point_id")
            if pid and "worksheet_template_id" not in payload:
                pt = points.browse(pid)
                if pt.test_type == "worksheet" and pt.worksheet_template_id:
                    payload["worksheet_template_id"] = pt.worksheet_template_id.id
        return super().create(vals_list)

    def _is_pass_fail_applicable(self):
        if self.test_type == "worksheet":
            return True
        inherited = getattr(super(), "_is_pass_fail_applicable", None)
        return inherited() if inherited else False

    def _get_backing_wizard(self):
        wiz_id = self.env.context.get("quality_wizard_id")
        if WIZARD_MODEL not in self.env:
            return False
        wiz_env = self.env[WIZARD_MODEL]
        return wiz_env.browse(wiz_id).exists() if wiz_id else wiz_env

    def _open_worksheet_with_wizard(self, wizard, from_failure=False):
        chk = self.ensure_one() or self
        ctx = _build_wizard_ctx(chk.env.context, wizard, chk, from_failure)
        return chk.with_context(ctx).action_quality_worksheet()

    def action_open_quality_check_wizard(self):
        queue = self._get_quality_wizard_checks()
        if queue and WIZARD_MODEL in self.env and queue[0].test_type == "worksheet":
            first = self._get_quality_wizard_current(queue)
            if first.test_type != "worksheet":
                first = queue[0]
            wiz = self.env[WIZARD_MODEL].create(
                {
                    "check_ids": [(6, 0, queue.ids)],
                    "current_check_id": first.id,
                    "position_current_check": queue.ids.index(first.id) + 1,
                }
            )
            return first._open_worksheet_with_wizard(
                wiz, from_failure=bool(self.env.context.get("from_failure_form"))
            )
        return super().action_open_quality_check_wizard()

    def action_quality_worksheet(self):
        chk = self.ensure_one() or self
        modal_view = chk.env.ref(QC_VALIDATE_VIEW_XMLID)
        return {
            "context": dict(chk.env.context),
            "name": _format_check_caption(chk),
            "res_id": chk.id,
            "res_model": chk._name,
            "target": "new",
            "type": "ir.actions.act_window",
            "view_mode": "form",
            "views": [(modal_view.id, "form")],
        }

    def action_worksheet_check(self):
        chk = self.ensure_one() or self
        if not chk.worksheet_template_id:
            raise UserError(
                _("Please select and fill out a worksheet before validating this check.")
            )
        passed = _domain_matches_check(chk, chk.point_id.worksheet_success_conditions)
        wiz = chk._get_backing_wizard()
        if wiz:
            wiz.current_check_id = chk
            return wiz.do_pass() if passed else wiz.do_fail()
        (chk.do_pass if passed else chk.do_fail)()
        return True

    def _delegate_wizard_step(self, hook_name):
        chk = self.ensure_one() or self
        wiz = chk._get_backing_wizard()
        return getattr(wiz, hook_name)() if wiz else dict(QC_CLOSE_MODAL)

    def action_worksheet_discard(self):
        chk = self.ensure_one() or self
        wiz = chk._get_backing_wizard()
        if wiz and chk.env.context.get("from_failure_form"):
            return wiz._open_failure_popup()
        return dict(QC_CLOSE_MODAL)

    def action_generate_next_window(self):
        return self._delegate_wizard_step("action_generate_next_window")

    def action_generate_previous_window(self):
        return self._delegate_wizard_step("action_generate_previous_window")

    def _get_props_formatted(self):
        chk = self.ensure_one() or self
        tpl = chk.worksheet_template_id
        return tpl._read_formatted_properties(chk) if tpl else []
