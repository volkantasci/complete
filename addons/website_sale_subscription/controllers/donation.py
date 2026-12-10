# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.addons.website_sale.controllers import donation as ws_donation
from odoo.http import request

from ..models.product_template import DONATION_XMLID


class SubscriptionDonationController(ws_donation.WebsiteSaleDonation):
    def _get_extra_donation_info(self):
        extra = super()._get_extra_donation_info()
        donation_ref = self.env.ref(DONATION_XMLID, raise_if_not_found=False)
        if not donation_ref:
            return extra
        donation_sudo = donation_ref.sudo()
        if not donation_sudo.active:
            return extra
        pricelist = request.pricelist if request and getattr(request, "pricelist", None) else None
        rules = donation_sudo._get_recurring_pricings(
            pricelist=pricelist,
            variant=donation_sudo.product_variant_id,
        )
        plans = [{"id": rule.plan_id.id, "name": rule.plan_id.name} for rule in rules]
        if not plans:
            return extra
        extra.update(
            {
                "recurring_product_template_id": donation_sudo.id,
                "recurring_product_id": donation_sudo.product_variant_id.id,
                "plans": plans,
            }
        )
        return extra
