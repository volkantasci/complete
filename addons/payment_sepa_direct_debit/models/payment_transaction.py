# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Payment transaction mandate linkage, token debit execution, and payment creation hooks."""

from odoo import _, api, fields, models
from odoo.addons.payment import utils as payment_utils

_SDD_CUSTOM_MODE = "sepa_direct_debit"


def _mandate_active_on(auth, ref_day):
    return bool(
        auth
        and auth.state == "active"
        and auth.start_date <= ref_day
        and (not auth.end_date or auth.end_date >= ref_day)
    )


class PaymentTransaction(models.Model):
    _inherit = "payment.transaction"

    mandate_id = fields.Many2one(
        "account.direct.debit.mandate",
        "SEPA Mandate",
        index="btree_not_null",
        ondelete="set null",
        copy=False,
    )

    @api.model_create_multi
    def create(self, vals_list):
        tok_api = self.env["payment.token"].sudo()
        for entry in vals_list:
            if entry.get("token_id") and not entry.get("mandate_id"):
                linked = tok_api.browse(entry["token_id"]).sdd_mandate_id
                if linked:
                    entry["mandate_id"] = linked.id
        return super().create(vals_list)

    def _get_specific_processing_values(self, processing_values):
        payload = super()._get_specific_processing_values(processing_values)
        if self.provider_id.custom_mode == _SDD_CUSTOM_MODE:
            return {
                **(payload or {}),
                "access_token": payment_utils.generate_access_token(self.reference, env=self.env),
            }
        return payload

    def _requires_payment_instructions(self):
        self.ensure_one()
        return (
            True
            if self.provider_id.custom_mode == _SDD_CUSTOM_MODE
            else super()._requires_payment_instructions()
        )

    def _send_payment_request(self):
        super()._send_payment_request()
        if self.provider_id.custom_mode != _SDD_CUSTOM_MODE:
            return
        auth = self.mandate_id or self.token_id.sdd_mandate_id
        writable = self.with_context(payment_safe_write=True)
        if not _mandate_active_on(auth, fields.Date.context_today(self)):
            writable._set_error(
                _("The linked SEPA Direct Debit mandate is no longer active or has expired.")
            )
            return
        if not writable.mandate_id:
            writable.mandate_id = auth
        writable._set_done()

    def _set_done(self, **kwargs) -> models.Model:
        confirmed = super()._set_done(**kwargs)
        for rec in confirmed.filtered(lambda t: t.provider_id.custom_mode == _SDD_CUSTOM_MODE):
            auth = rec.mandate_id or rec.token_id.sdd_mandate_id
            if not auth:
                continue
            writable = rec.sudo().with_context(payment_safe_write=True)
            if not writable.mandate_id:
                writable.mandate_id = auth
            if auth.state == "draft":
                auth.sudo()._confirm()
            if not writable.token_id and auth.state == "active":
                writable.token_id = writable.provider_id.sudo()._sdd_create_token_for_mandate(auth)
        return confirmed

    def _create_payment(self, **extra_create_values):
        self.ensure_one()
        if self.provider_id.custom_mode == _SDD_CUSTOM_MODE and self.mandate_id:
            merged = {**extra_create_values, "mandate_id": self.mandate_id.id}
            if self.mandate_id.partner_bank_id:
                merged.setdefault("return_partner_bank_id", self.mandate_id.partner_bank_id.id)
            extra_create_values = merged
        payment = super()._create_payment(**extra_create_values)
        return payment
