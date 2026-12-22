# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import _, http
from odoo.addons.account.controllers.portal import PortalAccount
from odoo.addons.helpdesk.controllers.portal import (
    HelpdeskCustomerPortal as BaseHelpdeskCustomerPortal,
)
from odoo.addons.portal.controllers.portal import pager as portal_pager
from odoo.exceptions import AccessError, MissingError
from odoo.http import request


class HelpdeskCustomerPortal(BaseHelpdeskCustomerPortal):
    def _readable_ticket_credit_notes(self, ticket):
        move_ids = ticket.sudo().invoice_ids.ids
        if not move_ids:
            return self.env["account.move"]
        moves = self.env["account.move"].browse(move_ids)
        return moves.filtered(lambda move: move.has_access("read"))

    def _build_ticket_page_values(self, ticket, access_token, **kwargs):
        values = super()._build_ticket_page_values(ticket, access_token, **kwargs)
        links = values.setdefault("ticket_link_section", [])
        if ticket.sudo().use_credit_notes:
            readable_moves = self._readable_ticket_credit_notes(ticket)
            if readable_moves:
                if len(readable_moves) == 1:
                    url = f"/my/invoices/{readable_moves.id}"
                    label = _("Credit Note")
                else:
                    url = f"/my/tickets/{ticket.id}/invoices"
                    label = _("Credit Notes")
                links.append({"label": label, "url": url, "sequence": 2})
        values["ticket_link_section"] = sorted(
            links, key=lambda link: link.get("sequence", 0)
        )
        values.setdefault("ticket_link_section_renderer", "helpdesk_account")
        return values

    @http.route(
        [
            "/my/tickets/<int:ticket_id>/invoices",
            "/my/tickets/<int:ticket_id>/invoices/page/<int:page>",
        ],
        type="http",
        auth="user",
        website=True,
    )
    def portal_ticket_invoices(
        self,
        ticket_id=None,
        page=1,
        date_begin=None,
        date_end=None,
        sortby=None,
        filterby=None,
        access_token=None,
        **kw,
    ):
        try:
            ticket = self._document_check_access("helpdesk.ticket", ticket_id, access_token)
        except (AccessError, MissingError):
            return request.redirect("/my")
        readable_moves = self._readable_ticket_credit_notes(ticket)
        url = f"/my/tickets/{ticket.id}/invoices"
        values = PortalAccount._prepare_my_invoices_values(
            self,
            page,
            date_begin,
            date_end,
            sortby,
            filterby,
            domain=[("id", "in", readable_moves.ids)],
            url=url,
        )
        pager = portal_pager(**values["pager"])
        invoices = values["invoices"](pager["offset"])
        values.update(
            {
                "invoices": invoices,
                "pager": pager,
                "ticket": ticket,
                "access_token": access_token,
            }
        )
        return request.render("account.portal_my_invoices", values)
