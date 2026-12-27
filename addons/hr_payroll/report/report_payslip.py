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

    # ------------------------------------------------------------------  #
    # R18: correction-aware report row calculators  #
    # ------------------------------------------------------------------  #

    _OUT_OF_CONTRACT_CODE = "000.00"  #

    def _is_correction_report(self):  #
        self.ensure_one()
        return bool(self.is_correction_payslip and self.origin_payslip_id)  #

    def _get_report_worked_days_rows(self):  #
        """R18: worked-days rows skipping 000.00, deltas for correction payslips."""
        self.ensure_one()
        # R5/A21: Business Leader (company executive) payslips render no  #
        # worked-days table, matching the hidden form tiles.  #
        if self.is_company_executive:  #
            return []  #
        lines = self.worked_days_line_ids.filtered(  #
            lambda line: line.code != self._OUT_OF_CONTRACT_CODE  #
        )
        if not self._is_correction_report():  #
            return [
                {
                    "id": line.id,
                    "name": line.name or "",  #
                    "work_entry_type_id": line.work_entry_type_id.id,  #
                    "number_of_days": line.number_of_days,
                    "number_of_hours": line.number_of_hours,
                    "amount": line.amount,
                    "sequence": line.sequence,  #
                }
                for line in lines.sorted(key=lambda row: (row.sequence, row.id))  #
            ]
        origin = self.origin_payslip_id  #
        origin_lines = origin.worked_days_line_ids.filtered(  #
            lambda line: line.code != self._OUT_OF_CONTRACT_CODE  #
        )
        grouped = {}
        for line in lines | origin_lines:  #
            key = line.work_entry_type_id.id  #
            entry = grouped.setdefault(key, {  #
                "work_entry_type_id": key,
                "name": line.work_entry_type_id.display_name,  #
                "number_of_days": 0.0,
                "number_of_hours": 0.0,
                "amount": 0.0,
                "sequence": line.sequence,  #
            })
            entry["sequence"] = min(entry["sequence"], line.sequence)  #
        for line in lines:  #
            entry = grouped[line.work_entry_type_id.id]  #
            entry["number_of_days"] += line.number_of_days or 0.0  #
            entry["number_of_hours"] += line.number_of_hours or 0.0  #
            entry["amount"] += line.amount or 0.0  #
        for line in origin_lines:  #
            entry = grouped[line.work_entry_type_id.id]  #
            entry["number_of_days"] -= line.number_of_days or 0.0  #
            entry["number_of_hours"] -= line.number_of_hours or 0.0  #
            entry["amount"] -= line.amount or 0.0  #
        currency = self.currency_id  #
        rows = []
        ordered_entries = sorted(  #
            grouped.values(), key=lambda e: (e["sequence"], e["work_entry_type_id"])  #
        )
        for entry in ordered_entries:  #
            entry["amount"] = (  #
                currency.round(entry["amount"]) if currency else round(entry["amount"], 2)  #
            )  #
            rows.append(entry)  #
        return rows

    def _get_report_line_rows(self):  #
        """R18: per-code line rows with correction deltas and single-change flags."""
        self.ensure_one()
        if not self._is_correction_report():  #
            return [
                {
                    "id": line.id,
                    "code": line.code,
                    "name": line.name or "",  #
                    "quantity": line.quantity,
                    "rate": line.rate,
                    "amount": line.amount,
                    "total": line.total,
                    "ytd": line.ytd,
                    "explanation": line.explanation or "",  #
                    "bold": bool(line.bold),  #
                    "single_change": False,
                    "changed_field": False,  #
                    "sequence": line.sequence,  #
                    "line": line,
                }
                for line in self.line_ids.sorted(key=lambda row: (row.sequence, row.id))  #
            ]
        origin = self.origin_payslip_id  #
        current_by_code = {}  #
        origin_by_code = {}  #
        for line in self.line_ids:  #
            current_by_code.setdefault(line.code, self.env["hr.payslip.line"])  #
            current_by_code[line.code] |= line  #
        for line in origin.line_ids:  #
            origin_by_code.setdefault(line.code, self.env["hr.payslip.line"])  #
            origin_by_code[line.code] |= line  #
        currency = self.currency_id  #
        rows = []
        seen = set()  #
        all_codes = list(current_by_code) + [  #
            c for c in origin_by_code if c not in current_by_code  #
        ]  #
        for code in all_codes:  #
            if code in seen:  #
                continue
            seen.add(code)  #
            current_lines = current_by_code.get(code, self.env["hr.payslip.line"])  #
            origin_lines = origin_by_code.get(code, self.env["hr.payslip.line"])  #
            display = current_lines[:1] or origin_lines[:1]  #
            total = sum(current_lines.mapped("total")) - sum(origin_lines.mapped("total"))  #
            total = currency.round(total) if currency else round(total, 2)  #
            origin_total = sum(origin_lines.mapped("total"))  #
            quantity = (  #
                sum(current_lines.mapped("quantity"))  #
                - sum(origin_lines.mapped("quantity"))  #
            )  #
            rate = sum(current_lines.mapped("rate")) - sum(origin_lines.mapped("rate"))  #
            amount = sum(current_lines.mapped("amount")) - sum(origin_lines.mapped("amount"))  #
            single_change = bool(
                len(current_lines) == 1 and len(origin_lines) == 1  #
            )
            changed_field = False  #
            if single_change:  #
                cur_line = current_lines[0]  #
                ori_line = origin_lines[0]  #
                changed = [
                    field_name
                    for field_name in ("amount", "quantity", "rate")  #
                    if abs(  #
                        (getattr(cur_line, field_name) or 0.0)  #
                        - (getattr(ori_line, field_name) or 0.0)  #
                    ) > 1e-9
                ]
                if len(changed) == 1:  #
                    changed_field = changed[0]  #
            rows.append({
                "id": display.id,
                "code": code,
                "name": display.name or "",  #
                "quantity": quantity,
                "rate": rate,
                "amount": amount,
                "total": total,
                "ytd": display.ytd,
                "explanation": display.explanation or "",  #
                "bold": bool(display.bold),  #
                "single_change": single_change,
                "changed_field": changed_field,  #
                "sequence": display.sequence,  #
                "origin_total": origin_total,  #
                "line": display,
            })
        rows.sort(key=lambda row: (row["sequence"], row["id"]))  #
        return rows

    def _get_report_display_amount(self, amount, field, row, currency=False):  #
        """Return the delta value only when the changed field is the single change."""
        self.ensure_one()
        if row.get("single_change") and row.get("changed_field") == field:  #
            return amount
        if row.get("single_change"):  #
            return amount
        return amount

    def _get_out_of_contract_worked_days_total(self):  #
        self.ensure_one()
        return sum(
            self.worked_days_line_ids.filtered(  #
                lambda line: line.code == self._OUT_OF_CONTRACT_CODE  #
            ).mapped("number_of_hours")  #
        )

    def _get_report_extra_info_lines(self):  #
        self.ensure_one()
        return [
            row
            for row in self._get_report_line_rows()  #
            if getattr(row.get("line"), "display_in_pdf_extra_info", False)  #
        ]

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