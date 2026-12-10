# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models
from odoo.addons.sale_subscription.models.sale_order import SUBSCRIPTION_PROGRESS_STATE
from odoo.fields import Domain


class ResPartnerWebsiteSubscription(models.Model):
    _inherit = "res.partner"

    def _get_order_fiscal_position_recompute_domain(self):
        base_domain = super()._get_order_fiscal_position_recompute_domain()
        partner_clause = Domain("partner_id", "in", self.ids) | Domain(
            "partner_shipping_id", "in", self.ids
        )
        subscription_domain = (
            Domain("state", "=", "sale")
            & Domain("locked", "=", False)
            & Domain("website_id", "!=", False)
            & Domain("subscription_state", "in", list(SUBSCRIPTION_PROGRESS_STATE))
            & partner_clause
        )
        return base_domain | subscription_domain
