# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models
from odoo.tools.bank_account_number import validate_iban


def _is_valid_iban(env, value):
    """Tell whether the given string is a syntactically valid IBAN."""
    if not value:
        return False
    try:
        validate_iban(env, value)
    except Exception:
        return False
    return True


class HrEmployeePayrollIso20022(models.Model):
    _inherit = "hr.employee"

    def _get_iso20022_bank_account(self):
        """Pick the bank account used for this employee's salary file."""
        self.ensure_one()
        empty_bank = self.env["res.partner.bank"]
        for field_name in ("bank_account_id", "personal_bank_account_id"):
            if field_name in self._fields:
                candidate = self[field_name]
                if candidate and candidate._name == "res.partner.bank":
                    return candidate
        contact = False
        for field_name in ("work_contact_id", "address_home_id"):
            if field_name in self._fields and self[field_name]:
                contact = self[field_name]
                break
        if not contact and "user_id" in self._fields and self.user_id:
            contact = self.user_id.partner_id
        if contact:
            return contact.bank_ids[:1]
        return empty_bank

    @staticmethod
    def _expand_iban_payload(employees_data):
        """Normalize a mapping payload into a list of candidate mappings."""
        if not isinstance(employees_data, dict):
            return employees_data
        expanded = []
        for key, value in employees_data.items():
            if isinstance(value, dict):
                row = dict(value)
                row.setdefault("employee", key)
                expanded.append(row)
            elif isinstance(value, str):
                expanded.append({"employee": key, "iban": value})
            else:
                expanded.append({"employee": key, "bank_account": value})
        return expanded

    def _resolve_iban_candidate(self, data, bank_model):
        """Return the employee and IBAN text described by one payload row."""
        employee = self.env["hr.employee"]
        bank_account = bank_model
        iban = False
        if isinstance(data, dict):
            employee = data.get("employee") or data.get("employee_id") or employee
            bank_account = (
                data.get("bank_account")
                or data.get("bank_account_id")
                or data.get("partner_bank_id")
                or bank_model
            )
            iban = data.get("iban") or data.get("account_number") or False
        elif isinstance(data, (tuple, list)):
            if data:
                employee = data[0]
            if len(data) > 1:
                second = data[1]
                if second and getattr(second, "_name", None) == "res.partner.bank":
                    bank_account = second
                elif isinstance(second, str):
                    iban = second
        else:
            record_kind = getattr(data, "_name", None)
            if record_kind == "hr.employee":
                employee = data
            elif record_kind == "hr.payslip":
                employee = data.employee_id
                bank_account = employee._get_iso20022_bank_account()
            elif record_kind == "res.partner.bank":
                bank_account = data
                for field_name in ("work_contact_id", "address_home_id"):
                    if field_name in self._fields:
                        found = self.search(
                            [(field_name, "=", data.partner_id.id)], limit=1
                        )
                        if found:
                            employee = found
                            break
            elif isinstance(data, int):
                employee = self.browse(data)
        if employee and isinstance(employee, int):
            employee = self.browse(employee)
        if bank_account and isinstance(bank_account, int):
            bank_account = bank_model.browse(bank_account)
        if not bank_account and employee:
            bank_account = employee._get_iso20022_bank_account()
        if not iban and bank_account:
            iban = bank_account.account_number
        return employee, iban

    def _get_invalid_iban_employee_ids(self, employees_data):
        """List employees whose IBAN is absent or fails validation.

        The payload accepts mappings (employee/employee_id plus
        bank_account/bank_account_id/partner_bank_id or iban/account_number),
        (employee, bank) tuples, integer ids and employee, payslip or bank
        records.
        """
        bank_model = self.env["res.partner.bank"]
        rows = self._expand_iban_payload(employees_data)
        bad_ids = []
        for data in rows or []:
            employee, iban = self._resolve_iban_candidate(data, bank_model)
            if not _is_valid_iban(self.env, iban):
                emp_id = employee.id if employee else False
                if emp_id and emp_id not in bad_ids:
                    bad_ids.append(emp_id)
        return bad_ids
