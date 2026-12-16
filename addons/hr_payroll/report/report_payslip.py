# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class HrPayslipReport(models.Model):  #
    _inherit = "hr.payslip"

    def _get_masked_bank_account(self):  #
        self.ensure_one()
        employee = self.employee_id
        bank_account = getattr(employee, "bank_account_id", False)  #
        if not bank_account:
            contact = getattr(employee, "work_contact_id", False)  #
            banks = getattr(contact, "bank_ids", False) if contact else False  #
            bank_account = banks[:1] if banks else False  #
        number = getattr(bank_account, "account_number", "") if bank_account else ""  #
        number = number or ""
        if not number:
            return ""
        return f"**** {number[-4:]}"

    def _get_report_lines(self):
        self.ensure_one()
        return self.line_ids.sorted(key=lambda line: (line.sequence, line.id))  #

    def _get_report_ytd_total(self):  #
        self.ensure_one()
        return sum(self.line_ids.mapped("ytd"))  #

    def _get_report_worked_days(self):  #
        self.ensure_one()
        return self.worked_days_line_ids.sorted(key=lambda line: (line.sequence, line.id))  #

    def _get_report_inputs(self):
        self.ensure_one()
        return self.input_line_ids.sorted(key=lambda line: (line.sequence, line.id))  #

    def _get_contribution_register_rows(self):  #
        self.ensure_one()
        rows = {}
        for line in self.line_ids:
            if not line.partner_id:
                continue
            key = (line.partner_id.id, line.salary_rule_id.id)  #
            row = rows.setdefault(key, {
                "partner": line.partner_id.display_name,  #
                "rule": line.salary_rule_id.name,  #
                "code": line.code,
                "amount": 0.0,
                "currency": line.currency_id.name or "",  #
            })
            row["amount"] += line.total or 0.0  #
        return list(rows.values())
