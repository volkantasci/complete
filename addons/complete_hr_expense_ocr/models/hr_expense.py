# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Expense receipt OCR digitization on hr.expense."""

from __future__ import annotations

import re
from typing import Any

from markupsafe import Markup, escape
from odoo import Command, _, models

CURRENCY_ALIASES = {"TL": "TRY", "₺": "TRY", "$": "USD", "€": "EUR", "£": "GBP"}
CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "meals": ("meal", "food", "restaurant", "yemek", "gıda"),
    "travel": ("travel", "flight", "ticket", "seyahat", "ulaşım", "bilet"),
    "accommodation": ("accommodation", "hotel", "lodging", "konaklama", "otel"),
    "fuel": ("fuel", "gas", "petrol", "yakıt", "akaryakıt"),
    "office": ("office", "supply", "stationery", "ofis", "kırtasiye"),
    "communication": ("communication", "phone", "internet", "iletişim", "telefon"),
}


class HrExpense(models.Model):
    _name = "hr.expense"
    _inherit = ["hr.expense", "complete.ocr.mixin"]

    def _ocr_doc_type(self) -> str:
        return "expense"

    def _ocr_can_digitize(self) -> bool:
        self.ensure_one()
        return self.state == "draft"

    def _ocr_company_scope(self) -> list[Any]:
        return ["|", ("company_id", "=", False), ("company_id", "=", self.company_id.id)]

    def _ocr_match_expense_product(self, category_hint: str | None):
        self.ensure_one()
        hint = (category_hint or "").strip().lower()
        keywords = CATEGORY_KEYWORDS.get(hint)
        empty = self.env["product.product"].browse()
        if not keywords:
            return empty
        domain = [("can_be_expensed", "=", True), *self._ocr_company_scope()]
        for product in self.env["product.product"].search(domain):
            lower_name = (product.name or "").lower()
            if any(kw in lower_name for kw in keywords):
                return product
        return empty

    def _ocr_match_purchase_tax(self, rate: float):
        self.ensure_one()
        domain = [
            ("company_id", "=", self.company_id.id),
            ("type_tax_use", "=", "purchase"),
            ("amount_type", "=", "percent"),
            ("active", "=", True),
        ]
        taxes = self.env["account.tax"].search(domain, order="sequence asc, id asc")
        matching = [tax for tax in taxes if abs(tax.amount - rate) < 0.01]
        if matching:
            matching.sort(key=lambda t: (not bool(t.price_include), t.sequence, t.id))
            return matching[0]
        return self.env["account.tax"].browse()

    def _ocr_match_vendor(self, vat_raw: str | None, name_raw: str | None):
        self.ensure_one()
        partner_model = self.env["res.partner"]
        scope = self._ocr_company_scope()
        clean_vat = re.sub(r"[^A-Za-z0-9]", "", vat_raw or "").upper()
        if clean_vat:
            candidates = {clean_vat}
            digits = re.sub(r"\D", "", clean_vat)
            if len(digits) in (10, 11):
                candidates.update({digits, f"TR{digits}"})
            match = partner_model.search([*scope, ("vat", "in", sorted(candidates))], limit=1)
            if match:
                return match
        clean_name = (name_raw or "").strip()
        if clean_name:
            match = partner_model.search([*scope, ("name", "=ilike", clean_name)], limit=1)
            if match:
                return match
        return partner_model.browse()

    def _ocr_apply_result(self, result: dict[str, Any], job=None) -> None:
        """Populate draft expense fields from receipt OCR extraction."""
        self.ensure_one()
        if not self._ocr_can_digitize():
            self.message_post(
                body=Markup("<p>%s</p>")
                % escape(_("Receipt OCR completed, but the expense is no longer in draft state.")),
                subtype_xmlid="mail.mt_note",
            )
            return

        vals: dict[str, Any] = {}
        description = (self._ocr_selected(result, "description") or "").strip()
        vendor_name = (self._ocr_selected(result, "supplier") or "").strip()
        if description:
            vals["name"] = description
        elif vendor_name and not self.name:
            vals["name"] = vendor_name

        receipt_date = self._ocr_parse_date(self._ocr_selected(result, "date"))
        if receipt_date:
            vals["date"] = receipt_date

        currency_code = (self._ocr_selected(result, "currency") or "").strip().upper()
        if currency_code:
            currency_code = CURRENCY_ALIASES.get(currency_code, currency_code)
            currency = self.env["res.currency"].search(
                [("name", "=", currency_code), ("active", "=", True)],
                limit=1,
            )
            if currency:
                vals["currency_id"] = currency.id

        category = self._ocr_selected(result, "category")
        matched_product = self._ocr_match_expense_product(category)
        if matched_product:
            vals["product_id"] = matched_product.id

        vendor = self._ocr_match_vendor(self._ocr_selected(result, "VAT_Number"), vendor_name)
        if vendor:
            vals["vendor_id"] = vendor.id

        tax_rate_raw = self._ocr_selected(result, "tax_rate")
        if tax_rate_raw is not None:
            tax_rate = self._ocr_parse_float(tax_rate_raw, -1.0)
            if tax_rate >= 0.0:
                tax = self._ocr_match_purchase_tax(tax_rate)
                if tax:
                    vals["tax_ids"] = [Command.set([tax.id])]

        total = self._ocr_parse_float(self._ocr_selected(result, "total"), 0.0)
        if total > 0.0:
            vals["total_amount_currency"] = total

        receipt_no = (self._ocr_selected(result, "receipt_number") or "").strip()
        payment_method = (self._ocr_selected(result, "payment_method") or "").strip()
        meta_lines = []
        if vendor_name:
            meta_lines.append(f"Vendor: {vendor_name}")
        if receipt_no:
            meta_lines.append(f"Receipt #: {receipt_no}")
        if payment_method:
            meta_lines.append(f"Payment: {payment_method}")
        if category:
            meta_lines.append(f"Category: {category}")
        if meta_lines and not self.description:
            vals["description"] = "\n".join(meta_lines)

        if vals:
            self.write(vals)

        summary = [
            _("Expense receipt OCR completed."),
            *meta_lines,
        ]
        if total > 0.0:
            summary.append(
                _(
                    "Total: %(amount).2f %(currency)s",
                    amount=total,
                    currency=currency_code or self.currency_id.name,
                )
            )
        body = Markup("<p>%s</p>") % Markup("<br/>").join(escape(line) for line in summary)
        self.message_post(body=body, subtype_xmlid="mail.mt_note")
