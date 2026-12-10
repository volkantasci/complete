# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.addons.sale_subscription.controllers.portal import SubscriptionCustomerPortal
from odoo.exceptions import AccessError, MissingError
from odoo.http import request, route


class WebsiteSaleSubscriptionPortal(SubscriptionCustomerPortal):
    @route()
    def portal_subscription_detail(self, order_id, access_token=None, **kw):
        try:
            order_sudo = self._document_check_access("sale.order", order_id, access_token)
        except (AccessError, MissingError):
            return request.redirect("/my/subscriptions")
        assigned_site = order_sudo.assigned_website_id
        if assigned_site and assigned_site != self.env.website:
            assigned_site._force()
            request.update_context(website_id=assigned_site.id)
        return super().portal_subscription_detail(order_id, access_token=access_token, **kw)
