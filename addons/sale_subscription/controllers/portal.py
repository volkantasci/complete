# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, http
from odoo.addons.account_payment.controllers.portal import PortalAccount
from odoo.addons.portal.controllers.portal import CustomerPortal
from odoo.addons.portal.controllers.portal import pager as portal_pager
from odoo.exceptions import AccessError, MissingError
from odoo.http import request


class SubscriptionPaymentFormMixin:
    def _get_extra_payment_form_values(
        self, sale_order_id=None, invoice_id=None, access_token=None, **kwargs
    ):
        values = (
            super()._get_extra_payment_form_values(
                sale_order_id=sale_order_id,
                invoice_id=invoice_id,
                access_token=access_token,
                **kwargs,
            )
            or {}
        )
        extra = {}
        if sale_order_id:
            order = request.env["sale.order"].sudo().browse(int(sale_order_id)).exists()
            if order.is_subscription:
                order = self._document_check_access("sale.order", order.id, access_token)
                extra.update(
                    {
                        "is_subscription": True,
                        "subscription_state": order.subscription_state,
                        "sale_order_id": order.id,
                    }
                )
        if invoice_id:
            invoice = request.env["account.move"].sudo().browse(int(invoice_id)).exists()
            if invoice and invoice.invoice_line_ids.subscription_id:
                invoice = self._document_check_access("account.move", invoice.id, access_token)
                extra.update(
                    {
                        "is_subscription": True,
                        "invoice_id": invoice.id,
                        "invoice_access_token": invoice.access_token,
                    }
                )
        values.update(extra)
        return values


class SubscriptionCustomerPortal(SubscriptionPaymentFormMixin, CustomerPortal):
    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        if "subscription_count" in counters:
            partner = request.env.user.partner_id
            domain = self._subscription_portal_domain(partner)
            values["subscription_count"] = (
                request.env["sale.order"].search_count(domain)
                if request.env["sale.order"].has_access("read")
                else 0
            )
        return values

    def _subscription_portal_domain(self, partner):
        return [
            ("is_subscription", "=", True),
            ("message_partner_ids", "child_of", [partner.commercial_partner_id.id]),
            ("state", "in", ("sent", "sale")),
        ]

    @http.route(
        ["/my/subscriptions", "/my/subscriptions/page/<int:page>"],
        type="http",
        auth="user",
        website=True,
    )
    def portal_my_subscriptions(self, page=1, sortby=None, **kw):
        partner = request.env.user.partner_id
        SaleOrder = request.env["sale.order"]
        domain = self._subscription_portal_domain(partner)
        total = SaleOrder.search_count(domain)
        pager = portal_pager(
            url="/my/subscriptions",
            total=total,
            page=page,
            step=self._items_per_page,
        )
        orders = SaleOrder.search(
            domain,
            order="next_invoice_date asc, id desc",
            limit=self._items_per_page,
            offset=pager["offset"],
        )
        values = self._prepare_portal_layout_values()
        values.update(
            {
                "subscriptions": orders,
                "page_name": "subscription",
                "pager": pager,
                "default_url": "/my/subscriptions",
            }
        )
        return request.render("sale_subscription.portal_my_subscriptions", values)

    @http.route(
        ["/my/subscriptions/<int:order_id>"],
        type="http",
        auth="public",
        website=True,
    )
    def portal_subscription_detail(self, order_id, access_token=None, **kw):
        try:
            order_sudo = self._document_check_access("sale.order", order_id, access_token)
        except (AccessError, MissingError):
            return request.redirect("/my/subscriptions")
        close_reasons = (
            request.env["sale.order.close.reason"].sudo().search([("visible_in_portal", "=", True)])
        )
        values = self._prepare_portal_layout_values()
        values.update(
            {
                "order": order_sudo,
                "object": order_sudo,
                "page_name": "subscription",
                "close_reasons": close_reasons,
                "access_token": access_token,
            }
        )
        return request.render("sale_subscription.portal_subscription_detail", values)

    @http.route(
        ["/my/subscriptions/<int:order_id>/pause"],
        type="http",
        auth="user",
        methods=["POST"],
        website=True,
    )
    def portal_subscription_pause(self, order_id, access_token=None, **kw):
        order_sudo = self._document_check_access("sale.order", order_id, access_token)
        if order_sudo.plan_id.pausable_by_user and order_sudo.subscription_state == "3_progress":
            order_sudo.write(
                {
                    "subscription_state": "4_paused",
                    "user_pause_start": fields.Date.context_today(order_sudo),
                }
            )
        return request.redirect(f"/my/subscriptions/{order_id}")

    @http.route(
        ["/my/subscriptions/<int:order_id>/resume"],
        type="http",
        auth="user",
        methods=["POST"],
        website=True,
    )
    def portal_subscription_resume(self, order_id, access_token=None, **kw):
        order_sudo = self._document_check_access("sale.order", order_id, access_token)
        if order_sudo.plan_id.pausable_by_user and order_sudo.subscription_state == "4_paused":
            order_sudo.resume_subscription()
        return request.redirect(f"/my/subscriptions/{order_id}")

    @http.route(
        ["/my/subscriptions/<int:order_id>/close"],
        type="http",
        auth="user",
        methods=["POST"],
        website=True,
    )
    def portal_subscription_close(self, order_id, close_reason_id=None, access_token=None, **kw):
        order_sudo = self._document_check_access("sale.order", order_id, access_token)
        if order_sudo.plan_id.user_closable and order_sudo.subscription_state in (
            "3_progress",
            "4_paused",
        ):
            reason_id = int(close_reason_id) if close_reason_id else False
            close_dt = (
                order_sudo.next_invoice_date
                if order_sudo.plan_id.user_closable_options == "end_of_period"
                and order_sudo.next_invoice_date
                else fields.Date.context_today(order_sudo)
            )
            order_sudo.set_close(
                close_reason_id=reason_id, close_date=close_dt, skip_invoice_check=True
            )
        return request.redirect(f"/my/subscriptions/{order_id}")

    @http.route(
        ["/my/subscriptions/<int:order_id>/change_plan"],
        type="http",
        auth="user",
        methods=["POST"],
        website=True,
    )
    def portal_subscription_change_plan(self, order_id, plan_id=None, access_token=None, **kw):
        order_sudo = self._document_check_access("sale.order", order_id, access_token)
        if plan_id and int(plan_id) in order_sudo.plan_id.related_plan_id.ids:
            order_sudo.write({"plan_id": int(plan_id)})
        return request.redirect(f"/my/subscriptions/{order_id}")

    @http.route(
        ["/my/subscriptions/<int:order_id>/upsell"],
        type="http",
        auth="user",
        methods=["POST"],
        website=True,
    )
    def portal_subscription_upsell(self, order_id, access_token=None, **kw):
        order_sudo = self._document_check_access("sale.order", order_id, access_token)
        if order_sudo.plan_id.user_quantity and order_sudo.subscription_state == "3_progress":
            order_sudo.prepare_upsell_order()
        return request.redirect(f"/my/subscriptions/{order_id}")

    @http.route(
        ["/my/subscriptions/<int:order_id>/renewal"],
        type="http",
        auth="user",
        methods=["POST"],
        website=True,
    )
    def portal_subscription_renewal(self, order_id, access_token=None, **kw):
        order_sudo = self._document_check_access("sale.order", order_id, access_token)
        if order_sudo.plan_id.user_extend and order_sudo.subscription_state in (
            "3_progress",
            "4_paused",
            "6_churn",
        ):
            order_sudo.prepare_renewal_order()
        return request.redirect(f"/my/subscriptions/{order_id}")


class SubscriptionInvoicePaymentPortal(SubscriptionPaymentFormMixin, PortalAccount):
    pass
