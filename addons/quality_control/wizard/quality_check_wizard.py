# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models


class CompleteQualityCheckWizard(models.TransientModel):
    _name = "quality.check.wizard"
    _description = "Quality Check Inspection Wizard"

    check_ids = fields.Many2many("quality.check", string="Checks")
    current_check_id = fields.Many2one("quality.check", string="Current Check", required=True)
    position_current_check = fields.Integer(string="Step", default=1)
    nb_checks = fields.Integer(string="Total Checks", compute="_calc_progress")
    is_last_check = fields.Boolean(string="Is Last", compute="_calc_progress")

    # Editable mirrors for current check
    title = fields.Char(related="current_check_id.title", readonly=True)
    product_id = fields.Many2one(related="current_check_id.product_id", readonly=True)
    lot_name = fields.Char(related="current_check_id.lot_name", readonly=True)
    test_type = fields.Char(related="current_check_id.test_type", readonly=True)
    note = fields.Html(related="current_check_id.note", readonly=True)
    norm_unit = fields.Char(related="current_check_id.norm_unit", readonly=True)
    measure = fields.Float(related="current_check_id.measure", readonly=False)
    picture = fields.Binary(related="current_check_id.picture", readonly=False)
    additional_note = fields.Text(related="current_check_id.additional_note", readonly=False)
    qty_line = fields.Float(related="current_check_id.qty_line", readonly=True)
    qty_failed = fields.Float(string="Failed Quantity")
    failure_location_id = fields.Many2one(
        "stock.location",
        string="Failure Location",
        domain=[("usage", "=", "internal")],
    )
    warning_message = fields.Text(string="Warning", compute="_calc_failure_texts")
    failure_message = fields.Html(string="Failure Instructions", compute="_calc_failure_texts")

    @api.depends("check_ids", "position_current_check")
    def _calc_progress(self):
        for wiz in self:
            total = len(wiz.check_ids)
            wiz.nb_checks = total
            wiz.is_last_check = total <= 1 or wiz.position_current_check >= total

    @api.depends("current_check_id", "current_check_id.measure", "current_check_id.point_id")
    def _calc_failure_texts(self):
        for wiz in self:
            chk = wiz.current_check_id
            pt = chk.point_id
            if pt and chk.test_type == "measure":
                unit = f" {pt.norm_unit}" if pt.norm_unit else ""
                wiz.warning_message = _(
                    "Measured value %(val).2f%(unit)s falls outside the allowed range "
                    "(%(lo).2f%(unit)s to %(hi).2f%(unit)s).",
                    val=chk.measure,
                    unit=unit,
                    lo=pt.tolerance_min,
                    hi=pt.tolerance_max,
                )
            else:
                wiz.warning_message = _("This quality inspection did not pass.")
            wiz.failure_message = pt.failure_message if pt else False

    def _launch_dialog(self, xmlid, caption):
        self.ensure_one()
        view_id = self.env.ref(xmlid).id
        return {
            "type": "ir.actions.act_window",
            "name": caption,
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "views": [(view_id, "form")],
            "target": "new",
        }

    def _open_step_popup(self):
        return self._launch_dialog(
            "quality_control.view_quality_check_wizard_form",
            _("Quality Check (%s / %s)", self.position_current_check, self.nb_checks),
        )

    def _open_failure_popup(self):
        return self._launch_dialog(
            "quality_control.view_quality_check_wizard_failure_form",
            _("Quality Check Failed"),
        )

    def do_pass(self):
        self.ensure_one()
        chk = self.current_check_id
        chk.do_pass()
        return self.action_generate_next_window()

    def do_fail(self):
        self.ensure_one()
        chk = self.current_check_id
        chk.do_fail()
        return self._open_failure_popup()

    def do_measure(self):
        self.ensure_one()
        return self.do_pass() if self.current_check_id._measure_passes() else self.do_fail()

    def confirm_measure(self):
        self.ensure_one()
        return self.confirm_fail()

    def confirm_fail(self):
        self.ensure_one()
        if self.failure_location_id:
            self.current_check_id._move_to_failure_location(
                self.failure_location_id.id, qty_failed=self.qty_failed
            )
        return self.action_generate_next_window()

    def correct_measure(self):
        self.ensure_one()
        self.current_check_id.write({"quality_state": "none", "measure_success": "none"})
        return self._open_step_popup()

    def _ordered_checks(self):
        """Checks of the wizard in deterministic sequence order (point sequence, id)."""
        return self.check_ids.sorted(
            key=lambda chk: (chk.point_id.sequence or 0, chk.id or 0)
        )

    def action_generate_next_window(self):
        self.ensure_one()
        ordered = self._ordered_checks()
        if self.position_current_check >= len(ordered):
            return {"type": "ir.actions.act_window_close"}
        nxt = self.position_current_check + 1
        self.write({"position_current_check": nxt, "current_check_id": ordered[nxt - 1].id})
        return self._open_step_popup()

    def action_generate_previous_window(self):
        self.ensure_one()
        ordered = self._ordered_checks()
        if self.position_current_check <= 1:
            return self._open_step_popup()
        prev = self.position_current_check - 1
        self.write({"position_current_check": prev, "current_check_id": ordered[prev - 1].id})
        return self._open_step_popup()
