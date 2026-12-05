# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from operator import itemgetter

from odoo import _, fields, http
from odoo.addons.portal.controllers.portal import CustomerPortal
from odoo.addons.portal.controllers.portal import pager as portal_pager
from odoo.http import request
from odoo.tools import groupby as groupbyelem


class AppointmentCustomerPortal(CustomerPortal):
    def _get_portal_appointments_domain(self):
        partner = request.env.user.partner_id
        return [
            ("appointment_type_id", "!=", False),
            ("partner_ids", "in", [partner.id]),
            ("user_id", "!=", request.env.uid),
        ]

    def _prepare_portal_counter_values(self, counter):
        if counter == "appointment_count":
            return ("calendar.event", self._get_portal_appointments_domain(), "sudo")
        return super()._prepare_portal_counter_values(counter)

    @http.route(
        ["/my/appointments", "/my/appointments/page/<int:page>"],
        type="http",
        auth="user",
        website=True,
    )
    def portal_my_appointments(
        self,
        page=1,
        sortby=None,
        filterby=None,
        search=None,
        search_in="all",
        groupby="none",
        **kwargs,
    ):
        values = self._prepare_portal_layout_values()
        Event = request.env["calendar.event"].sudo().with_context(active_test=False)
        domain = self._get_portal_appointments_domain()

        now = fields.Datetime.now()
        searchbar_filters = {
            "all": {"label": _("All"), "domain": []},
            "upcoming": {
                "label": _("Upcoming"),
                "domain": [("active", "=", True), ("stop", ">=", now)],
            },
            "past": {
                "label": _("Past"),
                "domain": [("stop", "<", now)],
            },
        }
        if filterby not in searchbar_filters:
            filterby = "all"
        domain += searchbar_filters[filterby]["domain"]

        searchbar_sortings = {
            "date": {"label": _("Date"), "order": "start desc"},
            "name": {"label": _("Name"), "order": "name asc"},
        }
        if sortby not in searchbar_sortings:
            sortby = "date"
        order = searchbar_sortings[sortby]["order"]

        searchbar_inputs = {
            "all": {"input": "all", "label": _("Search in All")},
            "name": {"input": "name", "label": _("Search in Name")},
            "responsible": {"input": "responsible", "label": _("Search in Responsible")},
            "description": {"input": "description", "label": _("Search in Description")},
        }
        if search and search_in:
            if search_in == "name":
                domain += [("name", "ilike", search)]
            elif search_in == "responsible":
                domain += [("user_id.name", "ilike", search)]
            elif search_in == "description":
                domain += [("description", "ilike", search)]
            else:
                domain += [
                    "|",
                    "|",
                    ("name", "ilike", search),
                    ("user_id.name", "ilike", search),
                    ("description", "ilike", search),
                ]

        searchbar_groupby = {
            "none": {"input": "none", "label": _("None")},
            "responsible": {"input": "responsible", "label": _("Responsible")},
            "status": {"input": "status", "label": _("Status")},
        }
        if groupby not in searchbar_groupby:
            groupby = "none"

        total = Event.search_count(domain)
        pager_data = portal_pager(
            url="/my/appointments",
            url_args={
                "sortby": sortby,
                "filterby": filterby,
                "search_in": search_in,
                "search": search,
                "groupby": groupby,
            },
            total=total,
            page=page,
            step=self._items_per_page,
        )
        appointments = Event.search(
            domain, order=order, limit=self._items_per_page, offset=pager_data["offset"]
        )

        if groupby == "responsible":
            grouped_appointments = [
                (
                    user.name if user else _("Unassigned"),
                    Event.concat(*g),
                )
                for user, g in groupbyelem(appointments, itemgetter("user_id"))
            ]
        elif groupby == "status":
            status_labels = dict(
                Event._fields["appointment_status"]._description_selection(request.env)
            )
            grouped_appointments = [
                (
                    status_labels.get(st, _("Other")),
                    Event.concat(*g),
                )
                for st, g in groupbyelem(appointments, itemgetter("appointment_status"))
            ]
        else:
            grouped_appointments = [(None, appointments)]

        values.update(
            {
                "appointments": appointments,
                "grouped_appointments": grouped_appointments,
                "page_name": "appointment",
                "default_url": "/my/appointments",
                "pager": pager_data,
                "searchbar_sortings": searchbar_sortings,
                "sortby": sortby,
                "searchbar_filters": searchbar_filters,
                "filterby": filterby,
                "searchbar_inputs": searchbar_inputs,
                "search_in": search_in,
                "search": search,
                "searchbar_groupby": searchbar_groupby,
                "groupby": groupby,
            }
        )
        return request.render("appointment.portal_my_appointments", values)
