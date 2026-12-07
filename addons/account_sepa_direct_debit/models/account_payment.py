# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""EUR currency enforcement, IBAN masking helpers, and pain.008 export hooks on payments."""

from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .sepa_utils import build_pain008_xml, mask_iban


class AccountPayment(models.Model):
    _inherit = "account.payment"

    sdd_mandate_scheme = fields.Selection(
        related="mandate_id.sdd_scheme", string="SDD Scheme", store=True, readonly=True
    )
    show_download_xml_button = fields.Boolean(
        compute="_compute_show_download_xml_button", string="Show Download XML"
    )

    @api.depends("is_matched", "is_sent", "payment_method_code", "payment_type", "state")
    def _compute_show_download_xml_button(self):
        sdd_set = frozenset(self.env["account.payment.method"]._get_sdd_payment_method_code())
        for rec in self:
            rec.show_download_xml_button = bool(
                rec.payment_type == "inbound"
                and rec.payment_method_code in sdd_set
                and rec.state in ("draft", "paid", "reconciled")
                and not rec.is_sent
                and not rec.is_matched
            )

    def _validate_mandate_for_posting(self):
        sdd_set = frozenset(self.env["account.payment.method"]._get_sdd_payment_method_code())
        if (
            self.payment_type == "inbound"
            and self.payment_method_code in sdd_set
            and self.currency_id
            and self.currency_id.name != "EUR"
        ):
            raise UserError(
                _(
                    "SEPA Direct Debit collections operate exclusively in EUR (got %(curr)s).",
                    curr=self.currency_id.name,
                )
            )
        super()._validate_mandate_for_posting()

    def generate_xml(self, company_id, required_collection_date, batch_booking=False, version=None):
        """Return raw UTF-8 ISO 20022 pain.008 XML document bytes for these collections."""
        if not self:
            raise UserError(_("No payments selected for SEPA XML generation."))
        schema_ver = version or self[0].journal_id.debit_sepa_pain_version
        return build_pain008_xml(
            self,
            version=schema_ver,
            collection_date=required_collection_date,
            batch_booking=bool(batch_booking),
        )

    def _sdd_masked_iban(self):
        self.ensure_one()
        raw = (
            self.mandate_id.partner_bank_id.account_number
            if self.mandate_id.partner_bank_id
            else ""
        )
        return mask_iban(raw)

    def _sdd_iban_last4(self):
        self.ensure_one()
        hidden = self._sdd_masked_iban()
        return hidden[-4:] if len(hidden) >= 4 else hidden

    def action_download_xml(self):
        if not self:
            raise UserError(_("Select at least one SEPA Direct Debit payment."))
        unposted = self.filtered(lambda r: r.state == "draft")
        if unposted:
            unposted.action_post()
        linked = self.mapped("batch_payment_id")
        if len(linked) == 1 and set(linked.payment_ids.ids) == set(self.ids):
            batch_rec = linked
        else:
            batch_rec = self.env["account.batch.payment"].browse(
                self.create_batch_payment()["res_id"]
            )
        if batch_rec.state == "draft":
            if not batch_rec.sdd_required_collection_date:
                batch_rec.sdd_required_collection_date = fields.Date.context_today(
                    self
                ) + timedelta(days=5)
            batch_rec.validate_batch()
        att = batch_rec.export_file_attachment_id
        if att:
            return {
                "type": "ir.actions.act_url",
                "url": f"/web/content/{att.id}?download=true",
                "target": "self",
            }
        return batch_rec.export_batch_payment()


class AccountPaymentRegister(models.TransientModel):
    _inherit = "account.payment.register"

    @api.depends("company_id", "currency_id", "line_ids", "needs_mandate_of_type", "payment_date")
    def _compute_mandate_availability(self):
        super()._compute_mandate_availability()
        for dlg in self:
            if (
                dlg.needs_mandate_of_type == "sepa"
                and dlg.currency_id
                and dlg.currency_id.name != "EUR"
            ):
                dlg.mandate_currency_warning = _(
                    "SEPA Direct Debit supports EUR payments only; "
                    "change the currency to EUR before confirming."
                )
