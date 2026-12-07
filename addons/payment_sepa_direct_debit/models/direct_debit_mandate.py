# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Online payment transaction linkage, validation emails, and token lifecycle on mandates."""

import base64

from odoo import _, api, fields, models

_TERMINAL_STATES = frozenset({"closed", "revoked", "cancelled"})
_ONLINE_SDD_MODE = "sepa_direct_debit"


class OnlineSepaMandate(models.Model):
    _inherit = "account.direct.debit.mandate"

    payment_transaction_ids = fields.One2many(
        "payment.transaction", "mandate_id", "Payment Transactions", readonly=True
    )
    payment_transaction_count = fields.Integer("Transactions", compute="_compute_tx_stats")
    is_online_payment = fields.Boolean("Initiated Online", compute="_compute_tx_stats")

    @api.depends("payment_transaction_ids")
    def _compute_tx_stats(self) -> None:
        for rec in self:
            total = len(rec.payment_transaction_ids)
            rec.payment_transaction_count = total
            rec.is_online_payment = bool(total)

    def _archive_linked_sdd_tokens(self):
        active_tokens = (
            self.env["payment.token"]
            .sudo()
            .search([("active", "=", True), ("sdd_mandate_id", "in", self.ids)])
        )
        if active_tokens:
            active_tokens.write({"active": False})

    def _ensure_sdd_provider_token(self):
        prov_api = self.env["payment.provider"].sudo()
        for rec in self.filtered(lambda r: r.mandate_type == "sepa" and r.state == "active"):
            owner_id = rec.company_id.id
            dom = [
                ("company_id", "=", owner_id),
                ("code", "=", "custom"),
                ("custom_mode", "=", _ONLINE_SDD_MODE),
                ("is_published", "=", True),
            ]
            prov = prov_api.search(dom, limit=1)
            if prov:
                prov._sdd_create_token_for_mandate(rec)

    def _render_confirmation_pdf(self):
        self.ensure_one()
        rep = self.env.ref("account_direct_debit.mandate_form_report", raise_if_not_found=False)
        if not rep:
            return []
        raw_pdf, _fmt = rep.sudo()._render_qweb_pdf(rep.report_name, res_ids=self.ids)
        token = (self.name or f"mandate_{self.id}").replace("/", "_")
        att = (
            self.env["ir.attachment"]
            .sudo()
            .create(
                {
                    "name": f"Mandate_{token}.pdf",
                    "type": "binary",
                    "raw": raw_pdf,
                    "res_model": self._name,
                    "res_id": self.id,
                    "mimetype": "application/pdf",
                }
            )
        )
        self.sudo().write(
            {
                "mandate_pdf_file": base64.b64encode(raw_pdf).decode("ascii"),
                "message_main_attachment_id": att.id,
            }
        )
        return [att.id]

    def _send_online_validation_email(self):
        self.ensure_one()
        att_ids = self._render_confirmation_pdf()
        tpl = self.env.ref(
            "payment_sepa_direct_debit.mail_template_sdd_mandate_validated",
            raise_if_not_found=False,
        )
        if tpl:
            self.sudo().message_post_with_source(
                tpl, attachment_ids=att_ids, message_type="comment", subtype_xmlid="mail.mt_comment"
            )

    def action_validate_mandate(self) -> bool:
        outcome = super().action_validate_mandate()
        self._ensure_sdd_provider_token()
        return outcome

    def _confirm(self):
        draft_sepa = self.filtered(lambda r: r.state == "draft" and r.mandate_type == "sepa")
        outcome = super()._confirm()
        for rec in draft_sepa.filtered(lambda r: r.state == "active"):
            rec._send_online_validation_email()
        draft_sepa._ensure_sdd_provider_token()
        return outcome

    def action_close_mandate(self) -> bool:
        outcome = super().action_close_mandate()
        self._archive_linked_sdd_tokens()
        return outcome

    def action_revoke_mandate(self) -> bool:
        outcome = super().action_revoke_mandate()
        self._archive_linked_sdd_tokens()
        return outcome

    def write(self, vals):
        outcome = super().write(vals)
        if vals.get("state") in _TERMINAL_STATES:
            self._archive_linked_sdd_tokens()
        return outcome

    def action_view_payment_transactions(self):
        self.ensure_one()
        return {
            "name": _("Payment Transactions"),
            "res_model": "payment.transaction",
            "type": "ir.actions.act_window",
            "view_mode": "list,form",
            "domain": [("mandate_id", "=", self.id)],
            "context": {"create": False},
        }
