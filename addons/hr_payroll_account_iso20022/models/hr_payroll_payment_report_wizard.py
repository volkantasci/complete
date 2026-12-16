# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64
import uuid

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools.bank_account_number import validate_iban

ISO20022_METHOD_CODES = ("sepa_ct", "iso20022", "iso20022_ch")
SEPA_PRIORITY_MAP = {"std": "NORM", "high": "HIGH", "sct": "HIGH"}


def _is_valid_iban(env, value):
    if not value:
        return False
    try:
        validate_iban(env, value)
    except Exception:
        return False
    return True


class HrPayrollPaymentReportWizardIso20022(models.TransientModel):
    _inherit = "hr.payroll.payment.report.wizard"

    export_format = fields.Selection(
        selection_add=[("sepa", "SEPA")],
        ondelete={"sepa": "set default"},
        default="sepa",
    )
    journal_id = fields.Many2one(
        comodel_name="account.journal",
        string="Bank Journal",
        domain="[('type', '=', 'bank'), ('outbound_payment_method_line_ids.code', "
        "'in', ['sepa_ct', 'iso20022', 'iso20022_ch'])]",
        default=lambda self: self._default_iso20022_journal(),
    )
    sepa_priority = fields.Selection(
        selection=[
            ("std", "Standard"),
            ("high", "High"),
            ("sct", "SCT (Instant Credit Transfer)"),
        ],
        string="Priority",
        default="std",
    )
    payment_method_line_id = fields.Many2one(
        comodel_name="account.payment.method.line",
        string="Payment Method",
        domain="[('code', 'in', ['sepa_ct', 'iso20022', 'iso20022_ch'])]",
        default=lambda self: self._default_iso20022_payment_method_line(),
    )

    @api.model
    def _iso20022_method_lines(self, journal):
        if not journal:
            return self.env["account.payment.method.line"]
        return journal.outbound_payment_method_line_ids.filtered(
            lambda line: line.code in ISO20022_METHOD_CODES
        )

    @api.model
    def _default_iso20022_journal(self):
        journals = self.env["account.journal"].search([
            ("type", "=", "bank"),
            ("company_id", "=", self.env.company.id),
        ])
        for journal in journals:
            if self._iso20022_method_lines(journal):
                return journal
        return journals[:1]

    @api.model
    def _default_iso20022_payment_method_line(self):
        journal = self._default_iso20022_journal()
        lines = self._iso20022_method_lines(journal)
        return lines.filtered(lambda line: line.code == "sepa_ct")[:1] or lines[:1]

    @api.onchange("journal_id")
    def _onchange_iso20022_journal_id(self):
        if not self.journal_id:
            return
        lines = self._iso20022_method_lines(self.journal_id)
        if self.payment_method_line_id not in lines:
            self.payment_method_line_id = (
                lines.filtered(lambda line: line.code == "sepa_ct")[:1] or lines[:1]
            )

    def _get_iso20022_payslips(self):
        if hasattr(self, "_get_payslips"):
            slips = self._get_payslips()
        else:
            slips = (
                self.payslip_ids if "payslip_ids" in self._fields else self.env["hr.payslip"]
            )
            if not slips and self.payslip_run_id:
                slips = self.payslip_run_id.slip_ids
        return slips.filtered(
            lambda slip: slip.state in ("validated", "paid")
            and not slip.credit_note
            and (slip.net_wage or 0.0) > 0.0
        )

    def _get_sepa_payment_partner(self, slip, bank_account):
        employee = slip.employee_id
        partner = False
        for field_name in ("work_contact_id", "address_home_id"):
            if field_name in employee._fields and employee[field_name]:
                partner = employee[field_name]
                break
        if not partner and "user_id" in employee._fields and employee.user_id:
            partner = employee.user_id.partner_id
        if not partner and bank_account:
            partner = bank_account.partner_id
        return partner

    def _create_sepa_binary(self):
        """Build the SEPA pain.001 salary payment file as UTF-8 XML bytes."""
        self.ensure_one()
        journal = self.journal_id
        if not journal:
            raise UserError(_("Select a bank journal before generating the SEPA file."))
        journal_bank = journal.bank_account_id
        if (
            not journal_bank
            or journal_bank.account_type != "iban"
            or not _is_valid_iban(self.env, journal_bank.account_number)
        ):
            raise UserError(_(
                "The bank journal '%(journal)s' must have a valid IBAN before "
                "generating a SEPA salary payment file.",
                journal=journal.display_name,
            ))
        method_line = self.payment_method_line_id
        if not method_line or method_line.code not in ISO20022_METHOD_CODES:
            lines = self._iso20022_method_lines(journal)
            method_line = (
                lines.filtered(lambda line: line.code == "sepa_ct")[:1] or lines[:1]
            )
        if not method_line:
            raise UserError(_(
                "The bank journal '%(journal)s' has no outbound SEPA/ISO 20022 "
                "payment method configured.",
                journal=journal.display_name,
            ))
        payslips = self._get_iso20022_payslips()
        if not payslips:
            raise UserError(_(
                "There is no validated payslip with a positive net wage to export."
            ))
        employees_data = []
        for slip in payslips:
            bank_account = slip.employee_id._get_iso20022_bank_account()
            employees_data.append({
                "employee": slip.employee_id,
                "bank_account": bank_account,
                "payslip": slip,
            })
        invalid_ids = self.env["hr.employee"]._get_invalid_iban_employee_ids(employees_data)
        if invalid_ids:
            invalid_employees = self.env["hr.employee"].browse(invalid_ids)
            raise UserError(_(
                "The following employees have a missing or invalid IBAN: %(employees)s",
                employees=", ".join(invalid_employees.mapped("name")),
            ))
        effective_date = (
            self.effective_date
            if "effective_date" in self._fields and self.effective_date
            else fields.Date.context_today(self)
        )
        payments = self.env["account.payment"]
        uetr_by_slip = {}
        for slip in payslips:
            employee = slip.employee_id
            bank_account = employee._get_iso20022_bank_account()
            partner = self._get_sepa_payment_partner(slip, bank_account)
            uetr = str(uuid.uuid4())
            uetr_by_slip[slip.id] = uetr
            currency = (
                slip.currency_id
                or journal.currency_id
                or self.env.company.currency_id
            )
            payments |= self.env["account.payment"].new({
                "payment_type": "outbound",
                "partner_type": "supplier",
                "partner_id": partner.id if partner else False,
                "amount": slip.net_wage,
                "currency_id": currency.id,
                "journal_id": journal.id,
                "payment_method_line_id": method_line.id,
                "date": effective_date,
                "memo": slip._get_iso20022_communication(bank_account),
                "partner_bank_id": bank_account.id,
                "name": (slip.name or employee.name or "Salary")[:35],
                "iso20022_priority": SEPA_PRIORITY_MAP.get(self.sepa_priority, "NORM"),
                "iso20022_charge_bearer": "SLEV",
                "iso20022_uetr": uetr,
            })
        xml_bytes = journal.with_context(
            sepa_payroll_sala=True
        ).create_iso20022_credit_transfer(
            payments,
            method_line.code,
            batch_booking=False,
        )
        for slip_id, uetr in uetr_by_slip.items():
            self.env["hr.payslip"].browse(slip_id).write({"iso20022_uetr": uetr})
        return xml_bytes

    def _get_sepa_filename(self):
        reference = (
            self.payslip_run_id.name
            if self.payslip_run_id and self.payslip_run_id.name
            else (self.effective_date or fields.Date.context_today(self))
        )
        safe_reference = "".join(
            char if char.isalnum() or char in ("-", "_") else "_"
            for char in str(reference)
        )
        return "SEPA_salary_%s.xml" % (safe_reference.strip("_") or "payment")

    def generate_payment_report(self):
        if self.export_format != "sepa":
            return super().generate_payment_report()
        self.ensure_one()
        xml_bytes = self._create_sepa_binary()
        encoded = base64.b64encode(xml_bytes).decode("ascii")
        filename = self._get_sepa_filename()
        values = {
            "payment_report": encoded,
            "payment_report_filename": filename,
        }
        self.write(values)
        now = fields.Datetime.now()
        if self.payslip_run_id:
            self.payslip_run_id.write({
                "payment_report": encoded,
                "payment_report_filename": filename,
                "payment_report_format": "sepa",
                "payment_report_date": now,
            })
        payslips = self._get_iso20022_payslips()
        if payslips:
            payslips.write({
                "payment_report": encoded,
                "payment_report_filename": filename,
                "payment_report_date": now,
            })
        return True
