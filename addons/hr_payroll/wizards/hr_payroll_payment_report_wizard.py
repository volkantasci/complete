# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64
import csv
import io

from odoo import api, fields, models  #


class HrPayrollPaymentReportWizard(models.TransientModel):  #
    _name = "hr.payroll.payment.report.wizard"  #
    _description = "Payroll Payment Report Wizard"  #

    payslip_run_id = fields.Many2one("hr.payslip.run", string="Pay Run")  #
    payslip_ids = fields.Many2many("hr.payslip", string="Payslips")  #
    unpaid_payslips = fields.Many2many(  #
        "hr.payslip",
        compute="_compute_unpaid_payslips",  #
        string="Unpaid Payslips",
    )
    export_format = fields.Selection(  #
        selection=[("csv", "CSV")],
        required=True,
        default="csv",
        string="Export Format",
    )
    effective_date = fields.Date(
        required=True,
        default=lambda self: fields.Date.context_today(self),  #
        string="Payment Date",
    )
    include_unpaid = fields.Boolean(string="Include Unpaid", default=True)  #
    payment_report = fields.Binary(string="Payment Report", attachment=True, readonly=True)  #
    payment_report_filename = fields.Char(readonly=True)  #

    @api.depends("payslip_ids", "payslip_run_id", "include_unpaid")  #
    def _compute_unpaid_payslips(self):  #
        for wizard in self:
            slips = wizard._get_payslips()  #
            wizard.unpaid_payslips = slips.filtered(  #
                lambda slip: slip.state != "paid"  #
            )

    def _get_payslips(self):
        self.ensure_one()
        slips = self.payslip_ids
        if not slips and self.payslip_run_id:  #
            slips = self.payslip_run_id.slip_ids  #
        slips = slips.filtered(lambda slip: slip.state != "cancel")  #
        if not self.include_unpaid:
            slips = slips.filtered(lambda slip: slip.state == "paid")  #
        return slips

    def _get_employee_iban(self, employee):  #
        bank_account = getattr(employee, "bank_account_id", False)  #
        if not bank_account:
            contact = getattr(employee, "work_contact_id", False)  #
            banks = getattr(contact, "bank_ids", False) if contact else False  #
            bank_account = banks[:1] if banks else False  #
        if not bank_account:
            return ""
        return getattr(bank_account, "account_number", "") or ""  #

    def generate_payment_report(self):  #
        for wizard in self:
            slips = wizard._get_payslips()  #
            output = io.StringIO()
            writer = csv.writer(output)
            writer.writerow([
                "Employee",
                "IBAN",
                "Net Salary",
                "Currency",
                "Payment Date",
            ])
            for slip in slips:
                writer.writerow([
                    slip.employee_id.name or "",
                    wizard._get_employee_iban(slip.employee_id),  #
                    f"{slip.net_wage:.2f}",
                    slip.currency_id.name or "",
                    fields.Date.to_string(wizard.effective_date),  #
                ])
            encoded = base64.b64encode(output.getvalue().encode("utf-8"))  #
            filename = (
                f"payment_report_{fields.Date.to_string(wizard.effective_date)}.csv"  #
            )
            wizard.write({
                "payment_report": encoded,
                "payment_report_filename": filename,  #
            })
            if wizard.payslip_run_id:
                wizard.payslip_run_id.write({
                    "payment_report": encoded,
                    "payment_report_filename": filename,  #
                    "payment_report_format": wizard.export_format,  #
                    "payment_report_date": fields.Datetime.now(),  #
                })
            for slip in slips:
                slip.write({
                    "payment_report": encoded,
                    "payment_report_filename": filename,  #
                    "payment_report_date": fields.Datetime.now(),  #
                })
        return True

    def mark_as_paid(self):
        for wizard in self:
            wizard.generate_payment_report()  #
            slips = wizard._get_payslips().filtered(  #
                lambda slip: slip.state == "validated"  #
            )
            slips.action_payslip_paid()
            if wizard.payslip_run_id:
                wizard.payslip_run_id.write({
                    "payment_report_format": wizard.export_format,  #
                    "payment_report_date": fields.Datetime.now(),  #
                })
        return True

    def download_report(self):
        self.ensure_one()
        if not self.payment_report:
            self.generate_payment_report()  #
        return {
            "type": "ir.actions.act_url",
            "url": (
                f"/web/content/?model={self._name}&id={self.id}"  #
                f"&field=payment_report&filename_field=payment_report_filename"  #
                "&download=true"
            ),
            "target": "self",
        }
