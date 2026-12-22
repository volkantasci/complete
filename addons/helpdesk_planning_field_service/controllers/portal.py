# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, http
from odoo.addons.helpdesk.controllers.portal import (
    HelpdeskCustomerPortal as HelpdeskCustomerPortalBase,
)
from odoo.addons.planning_field_service.controllers.portal import (
    FieldServiceCustomerPortal as FieldServiceCustomerPortalBase,
)
from odoo.addons.portal.controllers.portal import pager as portal_pager
from odoo.exceptions import AccessError, MissingError
from odoo.http import request


def _ticket_intervention_domain(ticket):
    Slot = request.env["planning.slot"].sudo()
    domain = [
        ("helpdesk_ticket_id", "=", ticket.id),
        ("state", "=", "4_completed"),
    ]
    availability = Slot._get_is_intervention_report_available_domain()
    if availability:
        domain += list(availability)
    return domain


class HelpdeskCustomerPortal(HelpdeskCustomerPortalBase):
    def _helpdesk_ticket_interventions(self, ticket):
        Slot = request.env["planning.slot"].sudo()
        slots = Slot.search(_ticket_intervention_domain(ticket))
        return slots.filtered(lambda slot: slot._is_intervention_report_available())

    def _build_ticket_page_values(self, ticket, access_token, **kwargs):
        values = super()._build_ticket_page_values(ticket, access_token, **kwargs)
        links = list(values.get("ticket_link_section") or [])
        interventions = self._helpdesk_ticket_interventions(ticket)
        if len(interventions) == 1:
            url = interventions.get_portal_url()
        elif len(interventions) > 1:
            url = f"/my/tickets/{ticket.id}/interventions"
        else:
            url = False
        if url:
            links.append(
                {
                    "sequence": 3,
                    "label": _("Field Service"),
                    "url": url,
                }
            )
        values["ticket_link_section"] = sorted(
            links, key=lambda link: link.get("sequence", 0)
        )
        values.setdefault(
            "ticket_link_section_renderer", "helpdesk_planning_field_service"
        )
        return values

    @http.route(
        [
            "/my/tickets/<int:ticket_id>/interventions",
            "/my/tickets/<int:ticket_id>/interventions/page/<int:page>",
        ],
        type="http",
        auth="user",
        website=True,
    )
    def portal_my_ticket_interventions(
        self, ticket_id, page=1, access_token=None, filterby="all", search="", **kw
    ):
        try:
            ticket = self._document_check_access("helpdesk.ticket", ticket_id, access_token)
        except (AccessError, MissingError):
            return request.redirect("/my")
        Slot = request.env["planning.slot"].sudo()
        domain = _ticket_intervention_domain(ticket)
        if search:
            domain += [
                "|",
                ("partner_id.name", "ilike", search),
                ("partner_city", "ilike", search),
            ]
        total = Slot.search_count(domain)
        pager = portal_pager(
            url=f"/my/tickets/{ticket.id}/interventions",
            url_args={"filterby": filterby, "search": search},
            total=total,
            page=page,
            step=20,
        )
        interventions = Slot.search(
            domain,
            order="end_datetime desc, id desc",
            limit=20,
            offset=pager["offset"],
        )
        values = self._prepare_portal_layout_values()
        values.update(
            {
                "page_name": "ticket",
                "ticket": ticket,
                "object": ticket,
                "interventions": interventions,
                "pager": pager,
                "filterby": filterby,
                "search": search,
                "default_url": f"/my/tickets/{ticket.id}/interventions",
                "selection": {"label": _("All"), "domain": []},
                "filters": [
                    {
                        "key": key,
                        "label": label,
                        "active": key == filterby,
                    }
                    for key, label in (
                        ("all", _("All")),
                        ("completed", _("Completed")),
                    )
                ],
            }
        )
        return request.render("planning_field_service.portal_field_service_list", values)


class FieldServiceCustomerPortal(FieldServiceCustomerPortalBase):
    @http.route()
    def portal_field_service_detail(
        self, intervention_id, access_token=None, report_type=None, download=None, **kw
    ):
        if report_type == "pdf":
            return super().portal_field_service_detail(
                intervention_id,
                access_token=access_token,
                report_type=report_type,
                download=download,
                **kw,
            )
        slot = self._field_service_check_access(intervention_id, access_token)
        ticket = slot.helpdesk_ticket_id
        ticket_portal_url = False
        if ticket:
            try:
                self._document_check_access("helpdesk.ticket", ticket.id)
                ticket_portal_url = ticket.get_portal_url()
            except (AccessError, MissingError):
                ticket_portal_url = False
        values = self._prepare_portal_layout_values()
        values.update(
            {
                "page_name": "field_service",
                "slot": slot,
                "intervention": slot,
                "access_token": slot.access_token,
                "can_sign": bool(slot._can_sign_report()),
                "is_signed": bool(slot.worksheet_signed_by),
                "helpdesk_ticket": ticket if ticket_portal_url else False,
                "ticket_portal_url": ticket_portal_url,
            }
        )
        return request.render(
            "planning_field_service.portal_field_service_detail", values
        )
