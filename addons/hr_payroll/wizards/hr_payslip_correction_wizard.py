# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models  #


class HrPayslipCorrectionWizard(models.TransientModel):  #
    _name = "hr.payslip.correction.wizard"  #
    _description = "Payslip Correction Wizard"  #

    employee_ids = fields.Many2many("hr.employee", string="Employees")  #
    payslip_ids = fields.Many2many("hr.payslip", string="Payslips")  #
    correction_choice = fields.Selection(  #
        selection=[
            ("single", "Single Payslip"),
            ("multi", "Multiple Payslips"),  #
        ],
        default="single",
        required=True,
        string="Correction Type",
    )
    correct_paid_payslips = fields.Boolean(  #
        string="Include Paid Payslips", default=True  #
    )
    payslip_count = fields.Integer(compute="_compute_payslip_count", string="Affected Payslips")  #

    def _compute_payslip_count(self):  #
        for wizard in self:  #
            wizard.payslip_count = len(wizard._get_affected_payslips())  #

    def _get_affected_payslips(self):  #
        self.ensure_one()
        slips = self.payslip_ids
        if not slips and self.employee_ids:  #
            slips = self.env["hr.payslip"].search([  #
                ("employee_id", "in", self.employee_ids.ids),  #
                ("state", "in", ("validated", "paid")),  #
            ])
        if not self.correct_paid_payslips:  #
            slips = slips.filtered(lambda slip: slip.state != "paid")  #
        return slips  #

    def action_adjust_payslip(self):  #
        """Open this wizard without the paid-payslip option (A22)."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("Adjust Payslips"),  #
            "res_model": self._name,
            "view_mode": "form",
            "target": "new",  #
            "res_id": self.id,  #
            "context": {"default_correct_paid_payslips": False},  #
        }

    def action_revert_payslips(self):  #
        refunds = self.env["hr.payslip"]  #
        for payslip in self._get_affected_payslips():  #
            if payslip.state not in ("validated", "paid"):  #
                continue
            refund = payslip.refund_sheet()  #
            payslip.write({"is_corrected": True})  #
            refunds |= refund
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("Refund Payslips"),  #
            "res_model": "hr.payslip",
            "view_mode": "list,form",
            "domain": [("id", "in", refunds.ids)],  #
        }

    def action_correct_payslips(self):  #
        replacements = self.env["hr.payslip"]  #
        for payslip in self._get_affected_payslips():  #
            replacement = self.env["hr.payslip"].create({  #
                "employee_id": payslip.employee_id.id,  #
                "version_id": payslip.version_id.id,  #
                "struct_id": payslip.struct_id.id,  #
                "date_from": payslip.date_from,  #
                "date_to": payslip.date_to,
                "company_id": payslip.company_id.id,  #
                "payslip_run_id": payslip.payslip_run_id.id,  #
                "origin_payslip_id": payslip.id,  #
                "is_correction_payslip": True,  #
            })
            replacement.compute_sheet()
            payslip.write({"is_corrected": True})  #
            replacements |= replacement
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("Corrected Payslips"),  #
            "res_model": "hr.payslip",
            "view_mode": "list,form",
            "domain": [("id", "in", replacements.ids)],  #
        }

    def action_keep_wrong_version(self):  #
        self._get_affected_payslips().write({"keep_wrong_version": True})  #
        return True