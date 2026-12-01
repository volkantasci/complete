# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from operator import itemgetter

from markupsafe import Markup
from odoo import _, http
from odoo.addons.portal.controllers.portal import CustomerPortal
from odoo.addons.portal.controllers.portal import pager as portal_pager
from odoo.exceptions import AccessError, MissingError
from odoo.fields import Domain
from odoo.http import request
from odoo.tools import groupby as groupbyelem


class HelpdeskCustomerPortal(CustomerPortal):
    def _prepare_portal_counter_values(self, counter):
        if counter == "ticket_count":
            return "helpdesk.ticket", self._helpdesk_portal_domain(), "read"
        return super()._prepare_portal_counter_values(counter)

    def _helpdesk_portal_domain(self):
        return []

    def _ticket_get_searchbar_sortings(self):
        return {
            "date": {"label": _("Newest"), "order": "create_date desc", "sequence": 1},
            "id": {"label": _("Reference"), "order": "id desc", "sequence": 2},
            "name": {"label": _("Subject"), "order": "name asc", "sequence": 3},
            "user": {"label": _("Assigned to"), "order": "user_id asc", "sequence": 4},
            "stage": {"label": _("Stage"), "order": "stage_id asc", "sequence": 5},
            "update": {
                "label": _("Last Stage Update"),
                "order": "date_last_stage_update desc",
                "sequence": 6,
            },
        }

    def _ticket_get_searchbar_filters(self):
        return {
            "all": {"label": _("All"), "domain": []},
            "assigned": {"label": _("Assigned"), "domain": [("user_id", "!=", False)]},
            "unassigned": {"label": _("Unassigned"), "domain": [("user_id", "=", False)]},
            "open": {"label": _("Open"), "domain": [("stage_id.fold", "=", False)]},
            "closed": {"label": _("Closed"), "domain": [("stage_id.fold", "=", True)]},
        }

    def _ticket_get_searchbar_groupby(self):
        return {
            "none": {"input": "none", "label": _("None"), "order": 1},
            "user": {"input": "user", "label": _("Assigned to"), "order": 2},
            "team": {"input": "team", "label": _("Helpdesk Team"), "order": 3},
            "stage": {"input": "stage", "label": _("Stage"), "order": 4},
            "status": {"input": "status", "label": _("Status"), "order": 5},
            "partner": {"input": "partner", "label": _("Customer"), "order": 6},
        }

    def _ticket_get_searchbar_inputs(self):
        return {
            "content": {
                "input": "content",
                "label": Markup(_('Search <span class="nolabel"> (in Content)</span>')),
                "order": 1,
            },
            "id": {"input": "id", "label": _("Search in Reference"), "order": 2},
            "message": {"input": "message", "label": _("Search in Messages"), "order": 3},
            "user": {"input": "user", "label": _("Search in Assigned to"), "order": 4},
            "status": {"input": "status", "label": _("Search in Stage"), "order": 5},
        }

    def _ticket_get_search_domain(self, search_in, search):
        search_domain = Domain.FALSE
        if search_in in ("content", "all"):
            search_domain |= Domain("name", "ilike", search) | Domain(
                "description", "ilike", search
            )
        if search_in in ("id", "all"):
            clean_ref = search.lstrip("#").strip()
            search_domain |= Domain("ticket_ref", "ilike", clean_ref)
            if clean_ref.isdigit():
                search_domain |= Domain("id", "=", int(clean_ref))
        if search_in in ("message", "all"):
            search_domain |= Domain("message_ids.body", "ilike", search)
        if search_in in ("user", "all"):
            search_domain |= Domain("user_id", "ilike", search)
        if search_in in ("status", "all"):
            search_domain |= Domain("stage_id", "ilike", search)
        return search_domain

    def _prepare_my_tickets_values(
        self,
        page=1,
        date_begin=None,
        date_end=None,
        sortby=None,
        filterby="all",
        search=None,
        groupby="none",
        search_in="content",
    ):
        values = self._prepare_portal_layout_values()
        Ticket = request.env["helpdesk.ticket"]
        domain = Domain(self._helpdesk_portal_domain())

        searchbar_sortings = self._ticket_get_searchbar_sortings()
        searchbar_filters = self._ticket_get_searchbar_filters()
        searchbar_groupby = self._ticket_get_searchbar_groupby()
        searchbar_inputs = self._ticket_get_searchbar_inputs()

        if not sortby or sortby not in searchbar_sortings:
            sortby = "date"
        if not filterby or filterby not in searchbar_filters:
            filterby = "all"
        if not groupby or groupby not in searchbar_groupby:
            groupby = "none"
        if not search_in or search_in not in searchbar_inputs:
            search_in = "content"

        order = searchbar_sortings[sortby]["order"]
        domain &= Domain(searchbar_filters[filterby]["domain"])

        if date_begin and date_end:
            domain &= Domain("create_date", ">", date_begin) & Domain("create_date", "<=", date_end)

        if search:
            domain &= self._ticket_get_search_domain(search_in, search.strip())

        ticket_count = Ticket.search_count(domain)
        pager_data = portal_pager(
            url="/my/tickets",
            url_args={
                "date_begin": date_begin,
                "date_end": date_end,
                "sortby": sortby,
                "filterby": filterby,
                "search_in": search_in,
                "search": search,
                "groupby": groupby,
            },
            total=ticket_count,
            page=page,
            step=self._items_per_page,
        )

        group_order = order
        if groupby == "user":
            group_order = f"user_id, {order}"
        elif groupby == "team":
            group_order = f"team_id, {order}"
        elif groupby == "stage":
            group_order = f"stage_id, {order}"
        elif groupby == "status":
            group_order = f"fold, {order}"
        elif groupby == "partner":
            group_order = f"partner_id, {order}"

        tickets = Ticket.search(
            domain,
            order=group_order,
            limit=self._items_per_page,
            offset=pager_data["offset"],
        )
        request.session["my_tickets_history"] = tickets.ids[:100]

        if groupby == "user":
            grouped_tickets = [
                Ticket.concat(*group) for _key, group in groupbyelem(tickets, itemgetter("user_id"))
            ]
        elif groupby == "team":
            grouped_tickets = [
                Ticket.concat(*group) for _key, group in groupbyelem(tickets, itemgetter("team_id"))
            ]
        elif groupby == "stage":
            grouped_tickets = [
                Ticket.concat(*group)
                for _key, group in groupbyelem(tickets, itemgetter("stage_id"))
            ]
        elif groupby == "status":
            grouped_tickets = [
                Ticket.concat(*group)
                for _key, group in groupbyelem(tickets, lambda t: bool(t.fold))
            ]
        elif groupby == "partner":
            grouped_tickets = [
                Ticket.concat(*group)
                for _key, group in groupbyelem(tickets, itemgetter("partner_id"))
            ]
        else:
            grouped_tickets = [tickets] if tickets else []

        values.update(
            {
                "date": date_begin,
                "date_end": date_end,
                "grouped_tickets": grouped_tickets,
                "tickets": tickets,
                "page_name": "ticket",
                "default_url": "/my/tickets",
                "pager": pager_data,
                "searchbar_sortings": searchbar_sortings,
                "searchbar_filters": searchbar_filters,
                "searchbar_groupby": searchbar_groupby,
                "searchbar_inputs": searchbar_inputs,
                "sortby": sortby,
                "filterby": filterby,
                "groupby": groupby,
                "search_in": search_in,
                "search": search,
            }
        )
        return values

    @http.route(
        ["/my/tickets", "/my/tickets/page/<int:page>"],
        type="http",
        auth="user",
        website=True,
    )
    def my_helpdesk_tickets(
        self,
        page=1,
        date_begin=None,
        date_end=None,
        sortby=None,
        filterby="all",
        search=None,
        groupby="none",
        search_in="content",
        **kw,
    ):
        values = self._prepare_my_tickets_values(
            page=page,
            date_begin=date_begin,
            date_end=date_end,
            sortby=sortby,
            filterby=filterby,
            search=search,
            groupby=groupby,
            search_in=search_in,
        )
        return request.render("helpdesk.portal_helpdesk_ticket", values)

    def _build_ticket_page_values(self, ticket, access_token, **kwargs):
        values = {
            "page_name": "ticket",
            "ticket": ticket,
            "object": ticket,
            "ticket_closed": bool(ticket.stage_id.fold),
            "preview_object": ticket,
            "user": request.env.user,
            "token": access_token,
        }
        return self._get_page_view_values(
            ticket,
            access_token,
            values,
            "my_tickets_history",
            False,
            **kwargs,
        )

    @http.route(
        [
            "/helpdesk/ticket/<int:ticket_id>",
            "/helpdesk/ticket/<int:ticket_id>/<access_token>",
            "/my/ticket/<int:ticket_id>",
            "/my/ticket/<int:ticket_id>/<access_token>",
        ],
        type="http",
        auth="public",
        website=True,
    )
    def tickets_followup(self, ticket_id=None, access_token=None, **kw):
        try:
            ticket_rec = self._document_check_access("helpdesk.ticket", ticket_id, access_token)
        except (AccessError, MissingError):
            return request.redirect("/my")
        values = self._build_ticket_page_values(ticket_rec, access_token, **kw)
        return request.render("helpdesk.tickets_followup", values)

    @http.route(
        [
            "/my/ticket/close/<int:ticket_id>",
            "/my/ticket/close/<int:ticket_id>/<access_token>",
        ],
        type="http",
        auth="public",
        website=True,
        methods=["POST"],
    )
    def ticket_close(self, ticket_id=None, access_token=None, **kw):
        try:
            ticket_rec = self._document_check_access("helpdesk.ticket", ticket_id, access_token)
        except (AccessError, MissingError):
            return request.redirect("/my")

        if not ticket_rec.team_id.allow_portal_ticket_closing:
            return request.redirect(ticket_rec.get_portal_url())

        if not ticket_rec.stage_id.fold:
            closing_stage = ticket_rec.team_id._get_closing_stage()
            if closing_stage:
                ticket_rec.write(
                    {
                        "stage_id": closing_stage.id,
                        "closed_by_partner": True,
                    }
                )
                ticket_rec.message_post(
                    body=_("Ticket closed by the customer."),
                    message_type="comment",
                    subtype_xmlid="mail.mt_comment",
                )

        redirect_url = f"/my/ticket/{ticket_rec.id}"
        if access_token:
            redirect_url = f"{redirect_url}/{access_token}"
        return request.redirect(f"{redirect_url}?ticket_closed=1")
