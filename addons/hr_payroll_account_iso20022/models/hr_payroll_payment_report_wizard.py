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
    _inherit = (
        'hr.payroll.payment.report.wizard'
    )

    export_format = fields.Selection(
        selection_add=[("sepa", "SEPA")],
        ondelete={"sepa": "set default"},
        default="sepa",
    )
    journal_id = fields.Many2one(
        comodel_name="account.journal",
        string="Bank Journal",
        domain=(
            "[('type', '=', 'bank'), "
            "('outbound_payment_method_line_ids.code', 'in', "
            "['sepa_ct', 'iso20022', 'iso20022_ch'])]"
        ),
        default=lambda self: self._default_iso20022_journal(),
    )
    sepa_priority = (
        fields.Selection(
            selection=[
                ("std", "Standard"),
                ("high", "High"),
                ("sct", "SCT (Instant Credit Transfer)"),
            ],
            string="Priority",
            default="std",
        )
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
        candidates = self.env["account.journal"].search(
            [
                ("type", "=", "bank"),
                ('company_id', '=', self.env.company.id),
            ]
        )
        for journal in candidates:
            if self._iso20022_method_lines(journal):
                return journal
        return candidates[:1]

    @api.model
    def _default_iso20022_payment_method_line(self):
        journal = self._default_iso20022_journal()
        available = self._iso20022_method_lines(journal)
        preferred = available.filtered(lambda line: line.code == "sepa_ct")[:1]
        return preferred or available[:1]

    @api.onchange("journal_id")
    def _onchange_iso20022_journal_id(self):
        if not self.journal_id:
            return
        available = self._iso20022_method_lines(self.journal_id)
        if self.payment_method_line_id not in available:
            preferred = available.filtered(lambda line: line.code == "sepa_ct")[:1]
            self.payment_method_line_id = preferred or available[:1]

    def _get_iso20022_payslips(self):
        if hasattr(self, "_get_payslips"):
            selected = self._get_payslips()
        else:
            selected = (
                self.payslip_ids
                if "payslip_ids" in self._fields
                else self.env["hr.payslip"]
            )
            if not selected and self.payslip_run_id:
                selected = self.payslip_run_id.slip_ids
        return selected.filtered(
            lambda slip: slip.state in ("validated", "paid")
            and not slip.credit_note
            and (slip.net_wage or 0.0) > 0.0
        )

    def _get_latest_payslip_date(self, payslips=None):
        """Return the latest accounting date among the wizard payslips.

        Each payslip's accounting date is its stored date when set, or the
        default accounting-date rule otherwise. Falls back to the wizard's
        payment date or today when there is no dated payslip.
        """
        self.ensure_one()
        if payslips is None:
            payslips = self._get_iso20022_payslips()
        dates = [slip._get_accounting_date() for slip in payslips if slip]
        dates = [value for value in dates if value]
        if dates:
            return max(dates)
        if "effective_date" in self._fields and self.effective_date:
            return self.effective_date
        return fields.Date.context_today(self)

    def _get_payment_date(self):
        """Payment date written into the SEPA file.

        The wizard always receives a default payment date from the Pay Run
        action, so a date left at that default follows the latest payslip
        accounting date; an explicitly chosen different date is kept.
        """
        today = fields.Date.context_today(self)
        selected = self.effective_date if "effective_date" in self._fields else False
        if selected and selected != today:
            return selected
        return self._get_latest_payslip_date()

    def _get_sepa_payment_date(self):
        """Backward-compatible alias for the SEPA payment date."""
        return self._get_payment_date()

    def _get_sepa_payment_partner(self, slip, bank_account):
        employee = slip.employee_id
        counterparty = False
        for field_name in ("work_contact_id", "address_home_id"):
            if field_name in employee._fields and employee[field_name]:
                counterparty = employee[field_name]
                break
        if (
            not counterparty
            and "user_id" in employee._fields
            and employee.user_id
        ):
            counterparty = employee.user_id.partner_id
        if not counterparty and bank_account:
            counterparty = bank_account.partner_id
        return counterparty

    def _create_sepa_binary(
        self,
    ):
        """Assemble the SEPA pain.001 salary file as UTF-8 XML bytes."""
        self.ensure_one()
        journal = self.journal_id
        if not journal:
            raise UserError(_("Choose a bank journal before creating a SEPA file."))
        journal_bank = journal.bank_account_id
        if (
            not journal_bank
            or journal_bank.account_type != "iban"
            or not _is_valid_iban(self.env, journal_bank.account_number)
        ):
            raise UserError(
                _(
                    "The bank journal '%(journal)s' needs a valid IBAN before "
                    "a SEPA salary file can be produced.",
                    journal=journal.display_name,
                )
            )
        method_line = self.payment_method_line_id
        if not method_line or method_line.code not in ISO20022_METHOD_CODES:
            configured = self._iso20022_method_lines(journal)
            preferred = configured.filtered(
                lambda line: line.code == "sepa_ct"
            )[:1]
            method_line = preferred or configured[:1]
        if not method_line:
            raise UserError(
                _(
                    "Journal '%(journal)s' has no outbound SEPA/ISO 20022 "
                    "payment method line yet.",
                    journal=journal.display_name,
                )
            )
        payslips = self._get_iso20022_payslips()
        if not payslips:
            raise UserError(
                _("No validated payslip with a positive net wage is available.")
            )
        payload = []
        for slip in payslips:
            bank_account = slip.employee_id._get_iso20022_bank_account()
            payload.append(
                {
                    "employee": slip.employee_id,
                    "bank_account": bank_account,
                    "payslip": slip,
                }
            )
        invalid_ids = self.env["hr.employee"]._get_invalid_iban_employee_ids(
            payload
        )
        if invalid_ids:
            invalid_employees = self.env["hr.employee"].browse(invalid_ids)
            raise UserError(
                _(
                    "These employees have an IBAN that is missing or invalid: "
                    "%(employees)s",
                    employees=", ".join(invalid_employees.mapped("name")),
                )
            )
        effective_date = self._get_payment_date()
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
            payments |= self.env["account.payment"].new(
                {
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
                    "iso20022_priority": SEPA_PRIORITY_MAP.get(
                        self.sepa_priority, "NORM"
                    ),
                    "iso20022_charge_bearer": "SLEV",
                    "iso20022_uetr": uetr,
                }
            )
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
        if self.payslip_run_id and self.payslip_run_id.name:
            raw_reference = self.payslip_run_id.name
        else:
            raw_reference = self._get_payment_date()
        cleaned = "".join(
            char if char.isalnum() or char in ("-", "_") else "_"
            for char in str(raw_reference)
        )
        return "SEPA_salary_%s.xml" % (cleaned.strip("_") or "payment")

    def generate_payment_report(
        self,
    ):
        if self.export_format != "sepa":
            return super().generate_payment_report()
        self.ensure_one()
        xml_bytes = self._create_sepa_binary()
        encoded = base64.b64encode(xml_bytes).decode("ascii")
        filename = self._get_sepa_filename()
        self.write(
            {
                "payment_report": encoded,
                "payment_report_filename": filename,
            }
        )
        timestamp = fields.Datetime.now()
        if self.payslip_run_id:
            self.payslip_run_id.write(
                {
                    "payment_report": encoded,
                    "payment_report_filename": filename,
                    "payment_report_format": "sepa",
                    "payment_report_date": timestamp,
                }
            )
        payslips = self._get_iso20022_payslips()
        if payslips:
            payslips.write(
                {
                    "payment_report": encoded,
                    "payment_report_filename": filename,
                    "payment_report_date": timestamp,
                }
            )
        return True
