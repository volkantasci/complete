# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import api, fields, models


class AccountExternalTaxMixin(
    models.AbstractModel,
):
    _name = "account.external.tax.mixin"
    _description = "External Tax Calculation Mixin"

    is_tax_computed_externally = (
        fields.Boolean(
            string="Taxes Computed Externally",
            compute="_compute_is_tax_computed_externally",
        )
    )

    @api.depends()
    def _compute_is_tax_computed_externally(
        self,
    ):
        for record in self:
            record.is_tax_computed_externally = False

    def _get_external_taxes(
        self,
    ):
        """Return the external tax data as (mapped_taxes, summary).

        Provider modules override this hook to call their tax engine. The
        default implementation leaves local calculation untouched.
        """
        return {}, ""

    def _set_external_taxes(self, mapped_taxes, summary):
        mapped_taxes = mapped_taxes or {}
        for move in self:
            if not move.is_tax_computed_externally:
                continue
            tax_lines = move.line_ids.filtered(
                lambda line: line.tax_line_id or line.tax_repartition_line_id
            )
            for line in tax_lines:
                keys = [line.tax_line_id.id, line.tax_repartition_line_id.id]
                amount = None
                for key in keys:
                    if key and key in mapped_taxes:
                        amount = mapped_taxes[key]
                        break
                if amount is None:
                    continue
                if isinstance(amount, dict):
                    amount = amount.get("amount", amount.get("tax_amount", 0.0))
                try:
                    amount = float(amount)
                except (TypeError, ValueError):
                    continue
                default_sign = -1.0 if move.move_type in ("out_invoice", "in_refund") else 1.0
                if line.balance < 0:
                    sign = -1.0
                elif line.balance > 0:
                    sign = 1.0
                else:
                    sign = default_sign
                if move.currency_id == move.company_currency_id:
                    balance = sign * amount
                    amount_currency = balance
                else:
                    date = move.invoice_date or move.date or fields.Date.context_today(move)
                    balance = sign * move.currency_id._convert(
                        amount,
                        move.company_currency_id,
                        move.company_id,
                        date,
                    )
                    amount_currency = sign * amount
                line.write({"balance": balance, "amount_currency": amount_currency})
            self._balance_external_tax_move(move)
            if summary:
                move.message_post(body=summary)
        return True

    def _balance_external_tax_move(self, move):
        difference = sum(move.line_ids.mapped("balance"))
        if move.currency_id.is_zero(difference):
            return
        term_lines = move.line_ids.filtered(lambda line: line.display_type == "payment_term")
        if not term_lines:
            return
        term_line = term_lines[-1]
        amount_currency_difference = difference
        if move.currency_id != move.company_currency_id:
            date = move.invoice_date or move.date or fields.Date.context_today(move)
            amount_currency_difference = move.company_currency_id._convert(
                difference,
                move.currency_id,
                move.company_id,
                date,
            )
        term_line.write(
            {
                "balance": term_line.balance - difference,
                "amount_currency": term_line.amount_currency - amount_currency_difference,
            }
        )

    def _void_external_taxes(
        self,
    ):
        moves = self.filtered(lambda record: record.is_tax_computed_externally)
        moves._uncommit_external_taxes()
        return True

    def _uncommit_external_taxes(
        self,
    ):
        return True

    def _get_lines_eligible_for_external_taxes(self):
        return self

    def _get_line_data_for_external_taxes(
        self,
    ):
        return []

    def _get_date_for_external_taxes(self):
        return fields.Date.context_today(self)

    def _filtered_external_tax_moves(
        self,
    ):
        return self.filtered(lambda record: record.is_tax_computed_externally)

    def _commit_external_taxes(self):
        moves = self._filtered_external_tax_moves()
        for move in moves:
            result = move._get_external_taxes()
            if isinstance(result, tuple) and len(result) == 2:
                mapped_taxes, summary = result
            else:
                mapped_taxes, summary = result or {}, ""
            move._set_external_taxes(mapped_taxes, summary)
        return moves

    def button_external_tax_calculation(
        self,
    ):
        self.ensure_one()
        self._commit_external_taxes()
        return True
