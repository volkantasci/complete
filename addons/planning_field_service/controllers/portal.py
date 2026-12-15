# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64

from odoo import _, http
from odoo.addons.portal.controllers.portal import CustomerPortal
from odoo.addons.portal.controllers.portal import pager as portal_pager
from odoo.exceptions import AccessError, MissingError
from odoo.http import request
from odoo.tools import BinaryBytes, consteq


class FieldServiceCustomerPortal(CustomerPortal):
    def _prepare_portal_counter_values(self, counter):
        if counter == "field_service_count":
            return "planning.slot", self._field_service_portal_domain(), "read"
        return super()._prepare_portal_counter_values(counter)

    def _field_service_portal_domain(self):
        partner = request.env.user.partner_id
        commercial = partner.commercial_partner_id
        if (
            not request.env["planning.slot"]
            .sudo()
            ._field_service_feature_enabled("planning.group_field_service_allow_customer_report")
        ):
            return [("id", "=", 0)]
        base = [
            ("state", "=", "4_completed"),
            ("partner_id", "child_of", commercial.id),
        ]
        available_domain = (
            request.env["planning.slot"].sudo()._get_is_intervention_report_available_domain()
        )
        if available_domain and available_domain != [("id", "=", 0)]:
            return base + available_domain
        return base

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        if "field_service_count" in counters:
            model = request.env["planning.slot"].sudo()
            values["field_service_count"] = model.search_count(self._field_service_portal_domain())
        return values

    def _field_service_get_selection(self, filterby):
        filters = {
            "all": {"label": _("All"), "domain": []},
            "scheduled": {"label": _("Scheduled"), "domain": [("state", "=", "2_published")]},
            "in_progress": {"label": _("In Progress"), "domain": [("state", "=", "3_in_progress")]},
            "completed": {"label": _("Completed"), "domain": [("state", "=", "4_completed")]},
        }
        return filters.get(filterby, filters["all"])

    def _field_service_check_access(self, intervention_id, access_token=None):
        slot_sudo = request.env["planning.slot"].sudo().browse(intervention_id).exists()
        if not slot_sudo or not slot_sudo._is_intervention_report_available():
            raise MissingError(_("This intervention report does not exist."))
        token = access_token or request.params.get("access_token")
        if token and slot_sudo.access_token and consteq(str(slot_sudo.access_token), str(token)):
            return slot_sudo
        if request.env.user._is_public():
            raise MissingError(_("This intervention report is not available."))
        partner = request.env.user.partner_id.commercial_partner_id
        if slot_sudo.partner_id and slot_sudo.partner_id.commercial_partner_id == partner:
            return slot_sudo
        if request.env.user.has_group("planning.group_planning_manager"):
            return slot_sudo
        raise AccessError(_("You cannot access this intervention report."))

    @http.route(
        ["/my/field-service", "/my/field-service/page/<int:page>"],
        type="http",
        auth="user",
        website=True,
    )
    def portal_my_field_service(self, page=1, filterby="all", search="", **kw):
        values = self._prepare_portal_layout_values()
        selection = self._field_service_get_selection(filterby)
        domain = self._field_service_portal_domain() + selection["domain"]
        if search:
            domain += ["|", ("partner_id.name", "ilike", search), ("partner_city", "ilike", search)]
        model = request.env["planning.slot"].sudo()
        total = model.search_count(domain)
        pager = portal_pager(
            url="/my/field-service",
            url_args={"filterby": filterby, "search": search},
            total=total,
            page=page,
            step=20,
        )
        interventions = model.search(
            domain, order="end_datetime desc, id desc", limit=20, offset=pager["offset"]
        )
        values.update(
            {
                "page_name": "field_service",
                "interventions": interventions,
                "pager": pager,
                "filterby": filterby,
                "search": search,
                "default_url": "/my/field-service",
                "selection": self._field_service_get_selection("all"),
                "filters": [
                    {"key": key, "label": val["label"], "active": key == filterby}
                    for key, val in {
                        "all": {"label": _("All")},
                        "scheduled": {"label": _("Scheduled")},
                        "in_progress": {"label": _("In Progress")},
                        "completed": {"label": _("Completed")},
                    }.items()
                ],
            }
        )
        return request.render("planning_field_service.portal_field_service_list", values)

    @http.route(
        ["/my/field-service/<int:intervention_id>"],
        type="http",
        auth="public",
        website=True,
    )
    def portal_field_service_detail(
        self, intervention_id, access_token=None, report_type=None, download=None, **kw
    ):
        slot = self._field_service_check_access(intervention_id, access_token)
        if report_type == "pdf":
            report = request.env.ref(
                "planning_field_service.intervention_report", raise_if_not_found=False
            )
            if report:
                pdf_content, _report_type = report.sudo()._render_qweb_pdf(report, res_ids=slot.ids)
                filename = f"field-service-report-{slot.id}.pdf"
                return request.make_response(
                    pdf_content,
                    headers=[
                        ("Content-Type", "application/pdf"),
                        ("Content-Length", len(pdf_content)),
                        ("Content-Disposition", f'attachment; filename="{filename}"'),
                    ],
                )
        values = self._prepare_portal_layout_values()
        values.update(
            {
                "page_name": "field_service",
                "slot": slot,
                "intervention": slot,
                "access_token": slot.access_token,
                "can_sign": bool(slot._can_sign_report()),
                "is_signed": bool(slot.worksheet_signed_by),
            }
        )
        return request.render("planning_field_service.portal_field_service_detail", values)

    @http.route(
        ["/my/field-service/<int:intervention_id>/sign"],
        type="jsonrpc",
        auth="public",
        methods=["POST"],
    )
    def portal_field_service_sign(
        self, intervention_id, name=None, signature=None, access_token=None, **kw
    ):
        slot = self._field_service_check_access(intervention_id, access_token)
        if slot.state != "4_completed":
            return {"error": _("Only completed interventions can be signed.")}
        if slot.worksheet_signed_by:
            return {"error": _("This report has already been signed.")}
        if not name or not str(name).strip():
            return {"error": _("Please enter the signer name.")}
        if not signature:
            return {"error": _("Please draw your signature.")}
        raw = signature
        if isinstance(raw, str) and raw.startswith("data:image"):
            raw = raw.split(",", 1)[-1]
        try:
            payload = base64.b64decode(raw)
        except (ValueError, TypeError):
            return {"error": _("The signature image is invalid.")}
        if not payload:
            return {"error": _("The signature image is empty.")}
        slot.sudo().write(
            {
                "worksheet_signature": BinaryBytes(payload, filename="signature.png"),
                "worksheet_signed_by": str(name).strip(),
            }
        )
        slot.sudo().message_post(
            body=_("Report signed electronically by %s.") % str(name).strip(),
            subtype_xmlid="mail.mt_note",
        )
        if slot._field_service_feature_enabled(
            "planning.group_field_service_allow_customer_ratings"
        ):
            slot.sudo()._send_intervention_rating_mail(force_send=False)
        return {"success": True, "signed_by": slot.worksheet_signed_by}
