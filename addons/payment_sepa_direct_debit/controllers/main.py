# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Public JSON-RPC endpoint linking customer IBAN input to a draft SEPA mandate."""

from odoo import _
from odoo.addons.payment import utils as payment_utils
from odoo.exceptions import ValidationError
from odoo.http import Controller, request, route
from odoo.tools.bank_account_number import normalize_account_number, validate_iban
from werkzeug.exceptions import NotFound

_ENDPOINT_PATH = "/payment/sepa_direct_debit/set_mandate"


class OnlineSepaCheckoutController(Controller):
    @route(_ENDPOINT_PATH, auth="public", methods=["POST"], type="jsonrpc")
    def sdd_set_mandate(self, reference: str, iban: str, access_token: str) -> dict:
        """Verify token & IBAN, attach or create a draft mandate, and set transaction pending."""
        tx_rec = (
            request.env["payment.transaction"]
            .sudo()
            .search([("reference", "=", reference)], limit=1)
        )
        if not tx_rec or not payment_utils.check_access_token(access_token, tx_rec.reference):
            raise NotFound()

        submitted = (iban or "").strip()
        if not submitted:
            raise ValidationError(_("Please enter a valid IBAN to authorize SEPA Direct Debit."))
        validate_iban(request.env, submitted)
        compact = normalize_account_number(submitted)

        auth = tx_rec.provider_id.sudo()._sdd_find_or_create_mandate(
            tx_rec.partner_id.commercial_partner_id, compact, tx_rec.company_id
        )
        writable = tx_rec.with_context(payment_safe_write=True)
        writable.write({"mandate_id": auth.id})
        writable._record({"reference": writable.reference})
        if writable.state == "draft":
            writable._set_pending()
        return {"mandate_id": auth.id, "reference": tx_rec.reference}
