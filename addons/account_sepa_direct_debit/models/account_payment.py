# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .sepa_utils import build_pain008_xml, mask_iban


class AccountPayment(models.Model):
    _inherit = "account.payment"

    sdd_mandate_scheme = fields.Selection(
        related="mandate_id.sdd_scheme",
        string="SDD Scheme",
        store=True,
        readonly=True,
    )
    show_download_xml_button = fields.Boolean(
        compute="_compute_show_download_xml_button",
    )

    @api.depends("payment_type", "payment_method_code", "state", "is_sent", "is_matched")
    def _compute_show_download_xml_button(self):
        sdd_codes = set(self.env["account.payment.method"]._get_sdd_payment_method_code())
        for pay in self:
            pay.show_download_xml_button = bool(
                pay.payment_type == "inbound"
                and pay.payment_method_code in sdd_codes
                and pay.state in ("draft", "paid", "reconciled")
                and not pay.is_sent
                and not pay.is_matched
            )

    def _validate_mandate_for_posting(self):
        sdd_codes = set(self.env["account.payment.method"]._get_sdd_payment_method_code())
        if self.payment_type == "inbound" and self.payment_method_code in sdd_codes:
            if self.currency_id and self.currency_id.name != "EUR":
                raise UserError(
                    _(
                        "SEPA Direct Debit collections operate exclusively in EUR (got %(curr)s).",
                        curr=self.currency_id.name,
                    )
                )
        super()._validate_mandate_for_posting()

    def generate_xml(
        self,
        company_id,
        required_collection_date,
        batch_booking=False,
        version=None,
    ):
        """Generate raw UTF-8 ISO 20022 pain.008 XML bytes for these payments."""
        if not self:
            raise UserError(_("No payments selected for SEPA XML generation."))
        resolved_version = version or self[0].journal_id.debit_sepa_pain_version
        return build_pain008_xml(
            self,
            version=resolved_version,
            collection_date=required_collection_date,
            batch_booking=bool(batch_booking),
        )

    def _sdd_masked_iban(self):
        self.ensure_one()
        iban = (
            self.mandate_id.partner_bank_id.account_number
            if self.mandate_id and self.mandate_id.partner_bank_id
            else ""
        )
        return mask_iban(iban)

    def _sdd_iban_last4(self):
        self.ensure_one()
        masked = self._sdd_masked_iban()
        return masked[-4:] if len(masked) >= 4 else masked

    def action_download_xml(self):
        if not self:
            raise UserError(_("Select at least one SEPA Direct Debit payment."))
        draft_payments = self.filtered(lambda p: p.state == "draft")
        if draft_payments:
            draft_payments.action_post()
        existing_batches = self.mapped("batch_payment_id")
        if (
            existing_batches
            and len(existing_batches) == 1
            and set(existing_batches.payment_ids.ids) == set(self.ids)
        ):
            batch = existing_batches
        else:
            res = self.create_batch_payment()
            batch = self.env["account.batch.payment"].browse(res["res_id"])
        if batch.state == "draft":
            if not batch.sdd_required_collection_date:
                batch.sdd_required_collection_date = fields.Date.context_today(self) + timedelta(
                    days=5
                )
            batch.validate_batch()
        if batch.export_file_attachment_id:
            return {
                "type": "ir.actions.act_url",
                "url": f"/web/content/{batch.export_file_attachment_id.id}?download=true",
                "target": "self",
            }
        return batch.export_batch_payment()


class AccountPaymentRegister(models.TransientModel):
    _inherit = "account.payment.register"

    @api.depends("needs_mandate_of_type", "line_ids", "payment_date", "company_id", "currency_id")
    def _compute_mandate_availability(self):
        super()._compute_mandate_availability()
        for wiz in self:
            if (
                wiz.needs_mandate_of_type == "sepa"
                and wiz.currency_id
                and wiz.currency_id.name != "EUR"
            ):
                wiz.mandate_currency_warning = _(
                    "SEPA Direct Debit supports EUR payments only; "
                    "change the currency to EUR before confirming."
                )
