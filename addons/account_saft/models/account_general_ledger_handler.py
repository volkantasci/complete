# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import logging

from odoo import fields, models

_logger = logging.getLogger(__name__)
PNL_TYPES = (
    "income",
    "income_other",
    "expense",
    "expense_depreciation",
    "expense_direct_cost",
    "expense_other",
)
TAX_DESCRIPTION_MAX_LENGTH = 70


def _tax_base_description(name):
    name = name or ""
    if not name.strip():
        return ""
    return name[:TAX_DESCRIPTION_MAX_LENGTH]


class AccountGeneralLedgerSaftHandler(models.AbstractModel):
    _inherit = "account.general.ledger.report.handler"

    def _saft_company(self, options=None):
        options = options or {}
        company_id = options.get("main_company_id")
        if company_id:
            company = self.env["res.company"].browse(int(company_id)).exists()
            if company:
                return company
        return self.env.company

    def _saft_has_company_id(self, company):
        identifiers = company.additional_identifiers or {}
        return any(bool(value) for value in identifiers.values())

    def _customize_warnings(self, report, options, warnings):
        company = self._saft_company(options)
        missing = []
        if not self._saft_has_company_id(company):
            missing.append(self.env._("Company ID"))
        if not company.phone:
            missing.append(self.env._("phone"))
        if not (company.city or company.zip):
            missing.append(self.env._("city or ZIP code"))
        if missing:
            warnings.append(
                {
                    "id": "company_data_warning",
                    "level": "warning",
                    "message": self.env._(
                        "Complete the company details before exporting SAF-T: %s.",
                        ", ".join(missing),
                    ),
                    "action_text": self.env._("Open Company"),
                    "action": self.action_fill_company_details(options, {}),
                    "template": "account_saft.company_data_warning",
                }
            )
        return warnings

    def action_fill_company_details(self, options, params=None):
        company = self._saft_company(options)
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Company"),
            "res_model": "res.company",
            "res_id": company.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
        }

    def _saft_get_account_type(self, account_type):
        return False

    def _saft_date_range(self, options):
        date_info = options.get("date") or {}
        date_from = date_info.get("date_from")
        date_to = date_info.get("date_to")
        if (not date_from or not date_to) and options.get("column_groups"):
            cg_date = options["column_groups"][0].get("date") or {}
            date_from = date_from or cg_date.get("date_from")
            date_to = date_to or cg_date.get("date_to")
        if not date_from or not date_to:
            today = fields.Date.context_today(self)
            fy = self.env.company.compute_fiscalyear_dates(today)
            date_from = date_from or fy["date_from"]
            date_to = date_to or fy["date_to"]
        return fields.Date.to_date(date_from), fields.Date.to_date(date_to)

    def _saft_extract_data(self, options):
        options = options or {}
        company = self._saft_company(options)
        date_from, date_to = self._saft_date_range(options)
        account_model = (
            self.env["account.account"].sudo().with_company(company).with_context(active_test=False)
        )
        accounts = account_model.search([("company_ids", "in", [company.id])], order="code, id")
        account_map = {
            account.id: {
                "id": account.id,
                "code": account.code or "",
                "name": account.name or "",
                "account_type": account.account_type or "",
                "opening_debit": 0.0,
                "opening_credit": 0.0,
                "opening_balance": 0.0,
                "debit": 0.0,
                "credit": 0.0,
                "balance": 0.0,
                "closing_debit": 0.0,
                "closing_credit": 0.0,
                "closing_balance": 0.0,
            }
            for account in accounts
        }
        aml_model = self.env["account.move.line"].sudo()
        lines = aml_model.search(
            [
                ("company_id", "=", company.id),
                ("parent_state", "=", "posted"),
                ("date", "<=", date_to),
            ]
        )
        for line in lines:
            slot = account_map.get(line.account_id.id)
            if not slot:
                continue
            if line.date < date_from:
                slot["opening_debit"] += line.debit or 0.0
                slot["opening_credit"] += line.credit or 0.0
                slot["opening_balance"] += line.balance or 0.0
            else:
                slot["debit"] += line.debit or 0.0
                slot["credit"] += line.credit or 0.0
                slot["balance"] += line.balance or 0.0
        for slot in account_map.values():
            slot["closing_debit"] = slot["opening_debit"] + slot["debit"]
            slot["closing_credit"] = slot["opening_credit"] + slot["credit"]
            slot["closing_balance"] = slot["opening_balance"] + slot["balance"]
        account_rows = sorted(
            account_map.values(), key=lambda item: (item["code"] or "", item["id"])
        )
        moves = (
            self.env["account.move"]
            .sudo()
            .search(
                [
                    ("company_id", "=", company.id),
                    ("state", "=", "posted"),
                    ("date", ">=", date_from),
                    ("date", "<=", date_to),
                ],
                order="date, id",
            )
        )
        move_rows = []
        partner_ids = set()
        for move in moves:
            line_rows = []
            for line in move.line_ids:
                if line.partner_id:
                    partner_ids.add(line.partner_id.id)
                line_rows.append(
                    {
                        "id": line.id,
                        "account_code": line.account_id.code or "",
                        "account_name": line.account_id.name or "",
                        "name": line.name or "",
                        "debit": line.debit or 0.0,
                        "credit": line.credit or 0.0,
                        "balance": line.balance or 0.0,
                        "partner_id": line.partner_id.id if line.partner_id else False,
                        "partner_name": line.partner_id.display_name if line.partner_id else "",
                        "date": fields.Date.to_string(line.date) if line.date else "",
                    }
                )
            move_rows.append(
                {
                    "id": move.id,
                    "name": move.name or "",
                    "ref": move.ref or "",
                    "date": fields.Date.to_string(move.date) if move.date else "",
                    "journal_id": move.journal_id.id,
                    "journal_code": move.journal_id.code or "",
                    "journal_name": move.journal_id.name or "",
                    "move_type": move.move_type,
                    "currency_code": move.currency_id.name or "",
                    "lines": line_rows,
                }
            )
        partner_model = (
            self.env["res.partner"].sudo().with_company(company).with_context(active_test=False)
        )
        partner_domain = [("company_id", "in", [False, company.id])]
        partners = partner_model.search(
            [*partner_domain, "|", ("customer_rank", ">", 0), ("supplier_rank", ">", 0)]
        )
        if partner_ids:
            partners |= partner_model.browse(list(partner_ids)).exists()

        def partner_row(partner):
            return {
                "id": partner.id,
                "name": partner.name or "",
                "ref": partner.ref or "",
                "vat": partner.vat or "",
                "street": partner.street or "",
                "city": partner.city or "",
                "zip": partner.zip or "",
                "country_code": partner.country_id.code or "",
                "phone": partner.phone or "",
                "email": partner.email or "",
            }

        customers = [partner_row(p) for p in partners if (p.customer_rank or 0) > 0]
        suppliers = [partner_row(p) for p in partners if (p.supplier_rank or 0) > 0]
        taxes = (
            self.env["account.tax"]
            .sudo()
            .with_company(company)
            .search([("company_id", "=", company.id)], order="id")
        )
        tax_rows = [
            {
                "id": tax.id,
                "name": tax.name or "",
                "tax_base_description": _tax_base_description(tax.name),
                "amount": tax.amount or 0.0,
                "amount_type": tax.amount_type or "",
                "type_tax_use": tax.type_tax_use or "",
                "price_include": bool(tax.price_include),
            }
            for tax in taxes
        ]
        journals = (
            self.env["account.journal"]
            .sudo()
            .with_company(company)
            .search([("company_id", "=", company.id)], order="id")
        )
        journal_rows = [
            {
                "id": journal.id,
                "code": journal.code or "",
                "name": journal.name or "",
                "type": journal.type or "",
            }
            for journal in journals
        ]
        total_debit = sum(m["debit"] for m in account_rows)
        total_credit = sum(m["credit"] for m in account_rows)
        total_balance = sum(m["balance"] for m in account_rows)
        undistributed = sum(
            slot["closing_balance"]
            for slot in account_map.values()
            if slot["account_type"] in PNL_TYPES
        )
        if abs(undistributed) > 1e-6:
            _logger.info(
                "SAF-T: undistributed earnings of %.2f detected for %s",
                undistributed,
                company.name,
            )
        return {
            "company": company,
            "date_from": date_from,
            "date_to": date_to,
            "accounts": account_rows,
            "customers": customers,
            "suppliers": suppliers,
            "taxes": tax_rows,
            "journals": journal_rows,
            "moves": move_rows,
            "totals": {
                "total_debit": total_debit,
                "total_credit": total_credit,
                "total_balance": total_balance,
                "number_of_entries": len(move_rows),
                "number_of_lines": sum(len(m["lines"]) for m in move_rows),
            },
            "undistributed_earnings": undistributed,
        }

    def _get_formatted_account_vals_list(self, report=None, options=None, account_rows=None):
        if isinstance(report, dict) and options is None:
            options = report
            report = None
        options = options or {}
        if account_rows is None:
            account_rows = self._saft_extract_data(options)["accounts"]
        return list(account_rows)

    def _saft_prepare_report_values(self, report=None, options=None, values=None):
        if isinstance(report, dict) and options is None:
            options = report
            report = None
        options = options or {}
        values = values or {}
        data = self._saft_extract_data(options) if "accounts" not in values else values
        company = data.get("company") or self._saft_company(options)
        date_from = data.get("date_from") or self._saft_date_range(options)[0]
        date_to = data.get("date_to") or self._saft_date_range(options)[1]
        accounts = self._get_formatted_account_vals_list(report, options, data.get("accounts"))
        additional_identifiers = company.additional_identifiers or {}
        company_identifier = (
            next((str(v) for v in additional_identifiers.values() if v), "")
            or company.vat
            or company.name
        )
        today = fields.Date.context_today(self)
        company_vals = {
            "id": company.id,
            "name": company.name or "",
            "company_id": company_identifier,
            "tax_registration_number": company.vat or "",
            "address": company.street or "",
            "city": company.city or "",
            "zip": company.zip or "",
            "country_code": company.country_id.code or "",
            "phone": company.phone or "",
            "email": company.email or "",
            "currency_code": company.currency_id.name or "",
        }
        header = {
            "audit_file_version": "2.0",
            "date_created": fields.Date.to_string(today),
            "software_company_name": "Complete",
            "software_id": "complete",
            "software_version": "20.0",
            "selection_start_date": fields.Date.to_string(date_from),
            "selection_end_date": fields.Date.to_string(date_to),
            "default_currency_code": company.currency_id.name or "",
        }
        return {
            "header": header,
            "company": company_vals,
            "accounts": accounts,
            "customers": data.get("customers") or [],
            "suppliers": data.get("suppliers") or [],
            "taxes": [
                {
                    **tax,
                    "tax_base_description": tax.get("tax_base_description")
                    or _tax_base_description(tax.get("name")),
                }
                for tax in (data.get("taxes") or [])
            ],
            "journals": data.get("journals") or [],
            "moves": data.get("moves") or [],
            "totals": data.get("totals")
            or {
                "total_debit": 0.0,
                "total_credit": 0.0,
                "total_balance": 0.0,
                "number_of_entries": 0,
                "number_of_lines": 0,
            },
            "undistributed_earnings": data.get("undistributed_earnings", 0.0),
        }

    def _get_report_values(self, report=None, options=None, values=None):
        if isinstance(report, dict) and options is None:
            options = report
            report = None
        options = options or {}
        data = self._saft_extract_data(options)
        if values:
            data.update(values)
        return self._saft_prepare_report_values(report, options, values=data)
