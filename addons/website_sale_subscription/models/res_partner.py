# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models
from odoo.addons.sale_subscription.models import sale_order as sub_order
from odoo.fields import Domain


class ResPartnerWebsiteSubscription(models.Model):
    _inherit = "res.partner"

    def _get_order_fiscal_position_recompute_domain(self):
        base_domain = super()._get_order_fiscal_position_recompute_domain()
        partner_clause = Domain("partner_id", "in", self.ids) | Domain(
            "partner_shipping_id", "in", self.ids
        )
        active_states = list(sub_order.SUBSCRIPTION_PROGRESS_STATE)
        subscription_domain = (
            Domain("state", "=", "sale")
            & Domain("locked", "=", False)
            & Domain("website_id", "!=", False)
            & Domain("subscription_state", "in", active_states)
            & partner_clause
        )
        return base_domain | subscription_domain
