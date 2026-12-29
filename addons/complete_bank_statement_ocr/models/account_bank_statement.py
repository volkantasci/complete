# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Bank statement OCR digitization on account.bank.statement via Complete AI Gateway."""

from __future__ import annotations

import hashlib
import re
from typing import Any

from markupsafe import Markup, escape
from odoo import _, fields, models
from odoo.exceptions import UserError

IBAN_RE = re.compile(r"\b(?:TR\d{2}[0-9A-Z]{16}|[A-Z]{2}\d{2}[A-Z0-9]{11,30})\b")
VKN_RE = re.compile(r"\b(?:\d{10}|\d{11})\b")
CURRENCY_ALIASES = {"TL": "TRY", "\u20ba": "TRY", "$": "USD", "\u20ac": "EUR", "\u00a3": "GBP"}
BALANCE_TOLERANCE = 0.05


def _clean_alnum(value: str | None) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", value or "").upper()


class AccountBankStatement(models.Model):
    _name = "account.bank.statement"
    _inherit = ["account.bank.statement", "complete.ocr.mixin", "mail.thread"]

    def _ocr_doc_type(self) -> str:
        return "bank_statement"

    def _ocr_can_digitize(self) -> bool:
        self.ensure_one()
        return not self.is_statement_posted

    def _ocr_resolve_journal(self, account_number: str | None):
        self.ensure_one()
        if self.journal_id:
            return self.journal_id
        company = self.company_id or self.env.company
        clean = _clean_alnum(account_number)
        if len(clean) >= 12:
            journal = self.env["account.journal"].search(
                [
                    ("company_id", "=", company.id),
                    ("type", "=", "bank"),
                    ("bank_account_id.sanitized_account_number", "=", clean),
                ],
                limit=1,
            )
            if journal:
                return journal
        journal = self.env["account.journal"].search(
            [("company_id", "=", company.id), ("type", "=", "bank")],
            order="id asc",
            limit=1,
        )
        if not journal:
            raise UserError(
                _(
                    "No bank journal is configured for company %s; create one before "
                    "digitizing bank statements.",
                    company.display_name,
                )
            )
        return journal

    def _ocr_resolve_currency(self, currency_code: str | None):
        code = (currency_code or "").strip().upper()
        if not code:
            return self.env["res.currency"]
        code = CURRENCY_ALIASES.get(code, code)
        return self.env["res.currency"].search(
            [("name", "=", code), ("active", "=", True)], limit=1
        )

    def _ocr_match_line_partner(self, text: str, partner_name: str):
        self.ensure_one()
        Partner = self.env["res.partner"]
        own_partner_ids = {self.company_id.partner_id.id} if self.company_id else set()
        company_domain = ["|", ("company_id", "=", False), ("company_id", "=", self.company_id.id)]
        haystack = " ".join(part for part in (text, partner_name) if part)
        for iban in IBAN_RE.findall(haystack.upper()):
            clean_iban = _clean_alnum(iban)
            if len(clean_iban) < 12:
                continue
            bank = self.env["res.partner.bank"].search(
                [("sanitized_account_number", "=", clean_iban)], limit=1
            )
            if bank and bank.partner_id and bank.partner_id.id not in own_partner_ids:
                return bank.partner_id
        for vkn in VKN_RE.findall(haystack):
            candidates = {vkn, f"TR{vkn}"}
            match = Partner.search(
                company_domain
                + [("vat", "in", sorted(candidates)), ("id", "not in", list(own_partner_ids))],
                limit=1,
            )
            if match:
                return match
        clean_name = (partner_name or "").strip()
        if clean_name:
            exact = Partner.search(
                company_domain
                + [("name", "=ilike", clean_name), ("id", "not in", list(own_partner_ids))],
                limit=1,
            )
            if exact:
                return exact
            if len(clean_name) >= 4:
                fuzzy = Partner.search(
                    company_domain
                    + [("name", "ilike", clean_name), ("id", "not in", list(own_partner_ids))],
                    limit=1,
                )
                if fuzzy:
                    return fuzzy
        return Partner

    @staticmethod
    def _ocr_line_key(parts: list[str], occurrence: dict[str, int]) -> str:
        base = "|".join(parts)
        occurrence[base] = occurrence.get(base, 0) + 1
        digest = hashlib.sha1(f"{base}#{occurrence[base]}".encode()).hexdigest()[:16]
        return f"ocr-{digest}"

    def _ocr_extract_lines(self, result: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
        self.ensure_one()
        parsed: list[dict[str, Any]] = []
        skipped = 0
        occurrence: dict[str, int] = {}
        for item in self._ocr_selected_list(result, "statement_lines"):
            if not isinstance(item, dict):
                skipped += 1
                continue
            amount = self._ocr_parse_float(item.get("amount"), None)
            if amount is None or isinstance(item.get("amount"), bool):
                skipped += 1
                continue
            date = self._ocr_parse_date(item.get("date"))
            description = str(
                item.get("description") or ""
            ).strip()
            reference = str(item.get("reference") or "").strip()
            partner_name = str(item.get("partner_name") or "").strip()
            balance = self._ocr_parse_float(item.get("balance"), None)
            key = self._ocr_line_key(
                [
                    date.isoformat() if date else "",
                    f"{amount:.2f}",
                    description,
                    reference,
                    f"{balance:.2f}" if balance is not None else "",
                ],
                occurrence,
            )
            parsed.append(
                {
                    "key": key,
                    "date": date,
                    "amount": amount,
                    "description": description,
                    "reference": reference,
                    "partner_name": partner_name,
                    "balance": balance,
                }
            )
        return parsed, skipped

    def _ocr_apply_result(self, result: dict[str, Any], job=None) -> None:
        self.ensure_one()
        if not isinstance(result, dict):
            result = {}
        if not self._ocr_can_digitize():
            self.message_post(
                body=Markup("<p>%s</p>")
                % escape(_("OCR result received, but statement is no longer a draft.")),
                subtype_xmlid="mail.mt_note",
            )
            return

        bank_name = str(self._ocr_selected(result, "bank_name", default=None) or "").strip()
        account_number = str(
            self._ocr_selected(result, "account_number", default=None) or ""
        ).strip()
        start_raw = self._ocr_selected(result, "balance_start", default=None)
        end_raw = self._ocr_selected(result, "balance_end", default=None)
        date_raw = self._ocr_selected(result, "date", default=None)
        currency_raw = str(self._ocr_selected(result, "currency", default=None) or "").strip()
        lines, skipped = self._ocr_extract_lines(result)

        header_fields = (start_raw, end_raw, date_raw, currency_raw, bank_name, account_number)
        has_any_header = any(value not in (None, "") for value in header_fields)
        if not lines and not has_any_header:
            raise UserError(
                _("OCR result is empty or unreadable; the bank statement could not be digitized.")
            )
        if not lines:
            raise UserError(
                _("OCR did not return any readable bank statement lines.")
            )

        journal = self.journal_id or self._ocr_resolve_journal(account_number)
        company = self.company_id or journal.company_id or self.env.company
        journal_currency = (
            journal.currency_id or journal.company_id.currency_id or company.currency_id
        )

        if currency_raw:
            ocr_currency = self._ocr_resolve_currency(currency_raw)
            if not ocr_currency:
                raise UserError(
                    _(
                        "OCR currency %s is not configured (or not active) in Odoo; "
                        "activate the currency and retry the digitization.",
                        currency_raw,
                    )
                )
            if journal_currency and ocr_currency != journal_currency:
                raise UserError(
                    _(
                        "OCR bank statement currency %(ocr)s does not match the journal "
                        "%(journal)s currency %(journal_currency)s.",
                        ocr=ocr_currency.name,
                        journal=journal.display_name,
                        journal_currency=journal_currency.name,
                    )
                )

        start_val = self._ocr_parse_float(start_raw, None) if start_raw is not None else None
        end_val = self._ocr_parse_float(end_raw, None) if end_raw is not None else None
        ocr_date = self._ocr_parse_date(date_raw)
        statement_date = ocr_date or next((line["date"] for line in lines if line["date"]), None)
        if not statement_date:
            statement_date = fields.Date.context_today(self)

        previous_ocr_lines = self.line_ids.filtered("ocr_line_key")
        if previous_ocr_lines:
            previous_ocr_lines.unlink()

        matched_names: list[str] = []
        unmatched_names: list[str] = []
        line_vals_list: list[dict[str, Any]] = []
        for index, line in enumerate(lines, start=1):
            search_text = " ".join(
                part for part in (line["description"], line["reference"]) if part
            )
            partner = self._ocr_match_line_partner(search_text, line["partner_name"])
            is_matched = bool(partner)
            label = (
                line["description"]
                or line["reference"]
                or line["partner_name"]
                or str(_("OCR Line %s", index))
            )
            vals: dict[str, Any] = {
                "statement_id": self.id,
                "journal_id": journal.id,
                "date": line["date"] or statement_date,
                "amount": line["amount"],
                "payment_ref": label,
                "partner_name": line["partner_name"] or False,
                "ocr_line_key": line["key"],
                "ocr_match_state": "matched" if is_matched else "unmatched",
                "sequence": index,
            }
            if line["reference"]:
                vals["ref"] = line["reference"]
            if partner:
                vals["partner_id"] = partner.id
                matched_names.append(line["partner_name"] or partner.display_name)
            else:
                unmatched_names.append(line["partner_name"] or label)
            line_vals_list.append(vals)

        created_lines = self.env["account.bank.statement.line"].with_context(
            from_statement_view=True
        ).create(line_vals_list)

        header_vals: dict[str, Any] = {}
        if statement_date:
            header_vals["date"] = statement_date
        if start_val is not None:
            header_vals["balance_start"] = start_val
        if end_val is not None:
            header_vals["balance_end_real"] = end_val
        if not self.reference:
            ref_parts = [part for part in (bank_name, account_number) if part]
            if ref_parts:
                header_vals["reference"] = " / ".join(ref_parts)
        if header_vals:
            self.write(header_vals)

        self.invalidate_recordset(
            [
                "balance_start",
                "balance_end",
                "balance_end_real",
                "is_complete",
                "is_valid",
                "date",
                "journal_id",
                "currency_id",
            ]
        )
        computed_end = self.balance_end
        computed_start = self.balance_start
        valid = self.is_valid

        notes = [
            _("Bank statement OCR digitization completed."),
            _("Bank: %s", bank_name or "-"),
            _("Account: %s", account_number or "-"),
            _("Statement date: %s", fields.Date.to_string(self.date) if self.date else "-"),
            _("Opening balance: %s", f"{start_val:.2f}" if start_val is not None else "-"),
            _("Ending balance (OCR): %s", f"{end_val:.2f}" if end_val is not None else "-"),
            _("Computed ending balance: %s", f"{computed_end:.2f}"),
            _(
                "Lines added: %s (matched: %s, unmatched: %s)",
                len(created_lines),
                len(matched_names),
                len(unmatched_names),
            ),
        ]
        if start_val is None:
            notes.append(
                _("Warning: opening balance not found in OCR; kept %s.", f"{computed_start:.2f}")
            )
        if end_val is None:
            notes.append(
                _(
                    "Warning: ending balance not found in OCR; using computed ending balance %s.",
                    f"{computed_end:.2f}",
                )
            )
        if end_val is not None and abs(computed_end - end_val) > BALANCE_TOLERANCE:
            notes.append(
                _(
                    "Warning: OCR ending balance (%(ocr).2f) differs from computed ending "
                    "balance (%(calc).2f). The statement is marked incomplete; please "
                    "verify the statement lines.",
                    ocr=end_val,
                    calc=computed_end,
                )
            )
        if not valid:
            notes.append(
                _(
                    "Warning: opening balance does not match the previous statement of "
                    "this journal."
                )
            )
        if skipped:
            notes.append(
                _(
                    "Warning: %s OCR statement line(s) with unreadable amounts were skipped.",
                    skipped,
                )
            )
        if unmatched_names:
            notes.append(
                _("Unmatched lines: %s", ", ".join(unmatched_names))
            )
        body = Markup("<p>%s</p>") % Markup("<br/>").join(escape(note) for note in notes)
        self.message_post(body=body, subtype_xmlid="mail.mt_note")
