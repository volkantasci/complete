# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _
from odoo.addons.payment import utils as payment_utils
from odoo.exceptions import ValidationError
from odoo.http import Controller, request, route
from odoo.tools.bank_account_number import normalize_account_number, validate_iban
from werkzeug.exceptions import NotFound


class SepaDirectDebitController(Controller):
    _set_mandate_route = "/payment/sepa_direct_debit/set_mandate"

    @route(_set_mandate_route, type="jsonrpc", auth="public", methods=["POST"])
    def sdd_set_mandate(self, reference, iban, access_token):
        """Validate submitted IBAN, link or create a draft SEPA mandate, and mark tx pending."""
        tx_sudo = (
            request.env["payment.transaction"]
            .sudo()
            .search([("reference", "=", reference)], limit=1)
        )
        if not tx_sudo or not payment_utils.check_access_token(access_token, tx_sudo.reference):
            raise NotFound()

        raw_iban = (iban or "").strip()
        if not raw_iban:
            raise ValidationError(_("Please enter a valid IBAN to authorize SEPA Direct Debit."))
        validate_iban(request.env, raw_iban)
        clean_iban = normalize_account_number(raw_iban)

        provider_sudo = tx_sudo.provider_id.sudo()
        mandate = provider_sudo._sdd_find_or_create_mandate(
            tx_sudo.partner_id.commercial_partner_id,
            clean_iban,
            tx_sudo.company_id,
        )
        safe_tx = tx_sudo.with_context(payment_safe_write=True)
        safe_tx.write({"mandate_id": mandate.id})
        safe_tx._record({"reference": safe_tx.reference})
        if safe_tx.state == "draft":
            safe_tx._set_pending()
        return {"mandate_id": mandate.id, "reference": tx_sudo.reference}
