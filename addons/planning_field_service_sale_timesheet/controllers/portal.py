# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, http
from odoo.http import request


class FieldServiceSalePortal(http.Controller):
    def _get_portal_slot(self, intervention_id, access_token=None):
        slot = request.env["planning.slot"].sudo().browse(int(intervention_id)).exists()
        if not slot:
            return slot
        if access_token and slot.access_token == access_token:
            return slot
        user = request.env.user
        if user._is_internal():
            return slot
        partner = user.partner_id.commercial_partner_id
        if slot.partner_id and slot.partner_id.commercial_partner_id == partner:
            return slot
        return request.env["planning.slot"]

    def _render_order_list(self, slot, title, domain, state_filter=None):
        if not slot:
            raise request.not_found()
        orders = request.env["sale.order"].sudo().search(domain)
        return request.render(
            "planning_field_service_sale_timesheet.portal_intervention_orders",
            {
                "slot": slot,
                "orders": orders,
                "title": title,
                "access_token": slot.access_token,
                "page_name": "field_service",
            },
        )

    @http.route(
        ["/my/field-service/<int:intervention_id>/quotes"],
        type="http",
        auth="public",
        website=True,
    )
    def portal_intervention_quotes(self, intervention_id, access_token=None, **kwargs):
        slot = self._get_portal_slot(intervention_id, access_token)
        if not slot:
            raise request.not_found()
        domain = [
            "|",
            ("planning_slot_id", "=", slot.id),
            ("order_line.planning_slot_id", "=", slot.id),
            ("state", "in", ["draft", "sent"]),
        ]
        return self._render_order_list(slot, _("Quotations"), domain)

    @http.route(
        ["/my/field-service/<int:intervention_id>/invoices"],
        type="http",
        auth="public",
        website=True,
    )
    def portal_intervention_invoices(self, intervention_id, access_token=None, **kwargs):
        slot = self._get_portal_slot(intervention_id, access_token)
        if not slot:
            raise request.not_found()
        domain = [
            "|",
            ("planning_slot_id", "=", slot.id),
            ("order_line.planning_slot_id", "=", slot.id),
            ("invoice_ids", "!=", False),
        ]
        return self._render_order_list(slot, _("Invoices"), domain)
