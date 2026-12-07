# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64

from odoo import _, api, fields, models


class AccountDirectDebitMandate(models.Model):
    _inherit = "account.direct.debit.mandate"

    payment_transaction_ids = fields.One2many(
        comodel_name="payment.transaction",
        inverse_name="mandate_id",
        string="Payment Transactions",
        readonly=True,
    )
    payment_transaction_count = fields.Integer(
        string="Transactions",
        compute="_compute_payment_transaction_stats",
    )
    is_online_payment = fields.Boolean(
        compute="_compute_payment_transaction_stats",
    )

    @api.depends("payment_transaction_ids")
    def _compute_payment_transaction_stats(self):
        for mandate in self:
            cnt = len(mandate.payment_transaction_ids)
            mandate.payment_transaction_count = cnt
            mandate.is_online_payment = cnt > 0

    def _archive_linked_sdd_tokens(self):
        tokens = (
            self.env["payment.token"]
            .sudo()
            .search([("sdd_mandate_id", "in", self.ids), ("active", "=", True)])
        )
        if tokens:
            tokens.write({"active": False})

    def _ensure_sdd_provider_token(self):
        provider_model = self.env["payment.provider"].sudo()
        for mandate in self.filtered(lambda m: m.mandate_type == "sepa" and m.state == "active"):
            provider = provider_model.search(
                [
                    ("code", "=", "custom"),
                    ("custom_mode", "=", "sepa_direct_debit"),
                    ("company_id", "=", mandate.company_id.id),
                    ("is_published", "=", True),
                ],
                limit=1,
            )
            if provider:
                provider._sdd_create_token_for_mandate(mandate)

    def _send_online_validation_email(self):
        self.ensure_one()
        report = self.env.ref("account_direct_debit.mandate_form_report", raise_if_not_found=False)
        attachment_ids = []
        if report:
            pdf_bytes, _ext = report.sudo()._render_qweb_pdf(report.report_name, res_ids=self.ids)
            b64 = base64.b64encode(pdf_bytes).decode("ascii")
            safe_ref = (self.name or f"mandate_{self.id}").replace("/", "_")
            att = (
                self.env["ir.attachment"]
                .sudo()
                .create(
                    {
                        "name": f"Mandate_{safe_ref}.pdf",
                        "type": "binary",
                        "raw": pdf_bytes,
                        "res_model": self._name,
                        "res_id": self.id,
                        "mimetype": "application/pdf",
                    }
                )
            )
            self.sudo().write({"mandate_pdf_file": b64, "message_main_attachment_id": att.id})
            attachment_ids.append(att.id)
        template = self.env.ref(
            "payment_sepa_direct_debit.mail_template_sdd_mandate_validated",
            raise_if_not_found=False,
        )
        if template:
            self.sudo().message_post_with_source(
                template,
                attachment_ids=attachment_ids,
                message_type="comment",
                subtype_xmlid="mail.mt_comment",
            )

    def action_validate_mandate(self):
        res = super().action_validate_mandate()
        self._ensure_sdd_provider_token()
        return res

    def _confirm(self):
        was_draft = self.filtered(lambda m: m.state == "draft" and m.mandate_type == "sepa")
        res = super()._confirm()
        for mandate in was_draft.filtered(lambda m: m.state == "active"):
            mandate._send_online_validation_email()
        was_draft._ensure_sdd_provider_token()
        return res

    def action_close_mandate(self):
        res = super().action_close_mandate()
        self._archive_linked_sdd_tokens()
        return res

    def action_revoke_mandate(self):
        res = super().action_revoke_mandate()
        self._archive_linked_sdd_tokens()
        return res

    def write(self, vals):
        res = super().write(vals)
        if vals.get("state") in ("closed", "revoked", "cancelled"):
            self._archive_linked_sdd_tokens()
        return res

    def action_view_payment_transactions(self):
        self.ensure_one()
        return {
            "name": _("Payment Transactions"),
            "type": "ir.actions.act_window",
            "res_model": "payment.transaction",
            "view_mode": "list,form",
            "domain": [("mandate_id", "=", self.id)],
            "context": {"create": False},
        }
