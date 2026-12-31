# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from urllib.parse import urlencode

from odoo import http
from odoo.addons.appointment.controllers.appointment import (
    AppointmentController,
    _parse_id_list,
)
from odoo.addons.portal.controllers.portal import pager as portal_pager
from odoo.http import request
from werkzeug.exceptions import Forbidden


class WebsiteAppointmentController(AppointmentController):
    def _website_type_visible(self, app_type, invite_token=None):
        """Return True when ``app_type`` may be used on the current website."""
        if invite_token:
            return True
        site = request.env.website
        if not site:
            return True
        if request.env.user._is_internal():
            return True
        return not app_type.website_id or app_type.website_id == site

    def _validate_invite_and_access(
        self,
        appointment_types,
        invite_token=None,
        filter_appointment_type_ids=None,
        filter_staff_user_ids=None,
        filter_resource_ids=None,
    ):
        result = super()._validate_invite_and_access(
            appointment_types,
            invite_token=invite_token,
            filter_appointment_type_ids=filter_appointment_type_ids,
            filter_staff_user_ids=filter_staff_user_ids,
            filter_resource_ids=filter_resource_ids,
        )
        for app_type in appointment_types:
            if not self._website_type_visible(app_type, invite_token=invite_token):
                raise Forbidden()
        return result

    @http.route()
    def appointment_type_index(
        self,
        page=1,
        invite_token=None,
        filter_appointment_type_ids=None,
        filter_staff_user_ids=None,
        filter_resource_ids=None,
        **kwargs,
    ):
        AppointmentType = request.env["appointment.type"].sudo()
        invite = request.env["appointment.invite"].sudo()
        domain = [("active", "=", True)]
        site = request.env.website
        is_internal = request.env.user._is_internal()

        if invite_token:
            invite = invite.search([("access_token", "=", invite_token)], limit=1)
            if not invite:
                raise Forbidden()
            allowed_ids = invite.appointment_type_ids.ids
            req_ids = _parse_id_list(filter_appointment_type_ids)
            if req_ids:
                if allowed_ids and not set(req_ids).issubset(set(allowed_ids)):
                    raise Forbidden()
                domain.append(("id", "in", req_ids))
            elif allowed_ids:
                domain.append(("id", "in", allowed_ids))
        else:
            if not is_internal:
                domain.append(("is_published", "=", True))
                if site:
                    domain.append(("website_id", "in", [False, site.id]))
            req_ids = _parse_id_list(filter_appointment_type_ids)
            if req_ids:
                domain.append(("id", "in", req_ids))

        all_types = AppointmentType.search(domain, order="sequence, id")
        if not invite_token and not is_internal:
            visitor_country = request.env.user.partner_id.country_id
            all_types = all_types.filtered(
                lambda at: (
                    not at.country_ids or not visitor_country or visitor_country in at.country_ids
                )
            )

        step = 12
        total = len(all_types)
        url_args = {}
        if invite_token:
            url_args["invite_token"] = invite_token
        if filter_appointment_type_ids:
            url_args["filter_appointment_type_ids"] = filter_appointment_type_ids
        if filter_staff_user_ids:
            url_args["filter_staff_user_ids"] = filter_staff_user_ids
        if filter_resource_ids:
            url_args["filter_resource_ids"] = filter_resource_ids

        pager_data = portal_pager(
            url="/appointment",
            total=total,
            page=page,
            step=step,
            url_args=url_args,
        )
        paged_types = all_types[pager_data["offset"] : pager_data["offset"] + step]
        query_suffix = f"?{urlencode(url_args)}" if url_args else ""

        return request.render(
            "appointment.appointments_list_layout",
            {
                "appointment_types": paged_types,
                "invite": invite,
                "pager": pager_data,
                "query_suffix": query_suffix,
                "is_appointment_manager": request.env.user.has_group(
                    "appointment.group_appointment_manager"
                ),
            },
        )
