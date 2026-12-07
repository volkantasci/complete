# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.addons.payment import utils as payment_utils


class PaymentTransaction(models.Model):
    _inherit = "payment.transaction"

    mandate_id = fields.Many2one(
        comodel_name="account.direct.debit.mandate",
        string="SEPA Mandate",
        index="btree_not_null",
        ondelete="set null",
        copy=False,
    )

    @api.model_create_multi
    def create(self, vals_list):
        token_model = self.env["payment.token"].sudo()
        for vals in vals_list:
            if not vals.get("mandate_id") and vals.get("token_id"):
                tok = token_model.browse(vals["token_id"])
                if tok.sdd_mandate_id:
                    vals["mandate_id"] = tok.sdd_mandate_id.id
        return super().create(vals_list)

    def _get_specific_processing_values(self, processing_values):
        res = super()._get_specific_processing_values(processing_values)
        if self.provider_id.custom_mode == "sepa_direct_debit":
            res = dict(res or {})
            res["access_token"] = payment_utils.generate_access_token(self.reference, env=self.env)
        return res

    def _requires_payment_instructions(self):
        self.ensure_one()
        if self.provider_id.custom_mode == "sepa_direct_debit":
            return True
        return super()._requires_payment_instructions()

    def _send_payment_request(self):
        super()._send_payment_request()
        if self.provider_id.custom_mode != "sepa_direct_debit":
            return
        mandate = self.mandate_id or self.token_id.sdd_mandate_id
        today = fields.Date.context_today(self)
        is_usable = (
            mandate
            and mandate.state == "active"
            and mandate.start_date <= today
            and (not mandate.end_date or mandate.end_date >= today)
        )
        safe_self = self.with_context(payment_safe_write=True)
        if not is_usable:
            safe_self._set_error(
                _("The linked SEPA Direct Debit mandate is no longer active or has expired.")
            )
            return
        if not safe_self.mandate_id:
            safe_self.mandate_id = mandate
        safe_self._set_done()

    def _set_done(self, *, state_message=None, extra_allowed_states=()):
        txs = super()._set_done(
            state_message=state_message, extra_allowed_states=extra_allowed_states
        )
        for tx in txs.filtered(lambda t: t.provider_id.custom_mode == "sepa_direct_debit"):
            mandate = tx.mandate_id or tx.token_id.sdd_mandate_id
            if not mandate:
                continue
            safe_tx = tx.sudo().with_context(payment_safe_write=True)
            if not safe_tx.mandate_id:
                safe_tx.mandate_id = mandate
            if mandate.state == "draft":
                mandate.sudo()._confirm()
            if not safe_tx.token_id and mandate.state == "active":
                token = safe_tx.provider_id.sudo()._sdd_create_token_for_mandate(mandate)
                safe_tx.token_id = token
        return txs

    def _create_payment(self, **extra_create_values):
        self.ensure_one()
        if self.provider_id.custom_mode == "sepa_direct_debit" and self.mandate_id:
            extra_create_values = {
                **extra_create_values,
                "mandate_id": self.mandate_id.id,
            }
            if self.mandate_id.partner_bank_id:
                extra_create_values.setdefault(
                    "return_partner_bank_id", self.mandate_id.partner_bank_id.id
                )
        return super()._create_payment(**extra_create_values)
