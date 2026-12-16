# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models
from odoo.tools.bank_account_number import validate_iban


def _is_valid_iban(env, value):
    """Return whether ``value`` is a syntactically valid IBAN."""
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
        """Return the employee's payroll bank account, when configured."""
        self.ensure_one()
        for field_name in ("bank_account_id", "personal_bank_account_id"):
            if field_name in self._fields:
                account = self[field_name]
                if account and account._name == "res.partner.bank":
                    return account
        partner = (
            self.work_contact_id
            if "work_contact_id" in self._fields
            else False
        ) or (
            self.address_home_id
            if "address_home_id" in self._fields
            else False
        )
        if not partner and "user_id" in self._fields and self.user_id:
            partner = self.user_id.partner_id
        if partner:
            return partner.bank_ids[:1]
        return self.env["res.partner.bank"]

    def _get_invalid_iban_employee_ids(self, employees_data):
        """Return the ids of employees whose IBAN is missing or invalid.

        ``employees_data`` accepts dicts (``employee``/``employee_id``,
        ``bank_account``/``bank_account_id``/``partner_bank_id``,
        ``iban``/``account_number``), ``(employee, bank)`` tuples or
        employee/payslip records.
        """
        bank_model = self.env["res.partner.bank"]
        if isinstance(employees_data, dict):
            items = []
            for key, value in employees_data.items():
                if isinstance(value, dict):
                    item = dict(value)
                    item.setdefault("employee", key)
                    items.append(item)
                elif isinstance(value, str):
                    items.append({"employee": key, "iban": value})
                else:
                    items.append({"employee": key, "bank_account": value})
            employees_data = items
        invalid_ids = []
        for data in employees_data or []:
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
            elif getattr(data, "_name", None) == "hr.employee":
                employee = data
            elif getattr(data, "_name", None) == "hr.payslip":
                employee = data.employee_id
                bank_account = data.employee_id._get_iso20022_bank_account()
            elif getattr(data, "_name", None) == "res.partner.bank":
                bank_account = data
                employee = self.browse()
                for field_name in ("work_contact_id", "address_home_id"):
                    if field_name in self._fields:
                        employee = self.search(
                            [(field_name, "=", data.partner_id.id)], limit=1
                        )
                        if employee:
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
            if not _is_valid_iban(self.env, iban):
                emp_id = employee.id if employee else False
                if emp_id and emp_id not in invalid_ids:
                    invalid_ids.append(emp_id)
        return invalid_ids
