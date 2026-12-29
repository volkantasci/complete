# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64

from odoo import _, http
from odoo.addons.mail_plugin.controllers.mail_plugin import MailPluginController
from odoo.fields import Domain
from odoo.http import request
from odoo.tools.image import image_data_uri


class MailPluginController(MailPluginController):
    @http.route("/mail_plugin/ticket/create", type="jsonrpc", auth="outlook", cors="*")
    def create_ticket(
        self,
        email_subject=None,
        email_body=None,
        partner_id=None,
        partner_email=None,
        partner_name=None,
        attachments=None,
        **kwargs,
    ):
        if partner_id:
            try:
                partner = request.env["res.partner"].browse(int(partner_id)).exists()
            except (TypeError, ValueError):
                partner = request.env["res.partner"]
            if not partner:
                return {"error": "partner_not_found"}
        else:
            partner = self._search_or_create_partner(partner_email, partner_name)
        company = partner.company_id or request.env.company
        Ticket = request.env["helpdesk.ticket"].with_company(company)
        team = Ticket._default_team_id()
        if team and partner.company_id and team.company_id != partner.company_id:
            team = (
                request.env["helpdesk.team"]
                .sudo()
                .search(
                    [("company_id", "=", partner.company_id.id)],
                    order="sequence, id",
                    limit=1,
                )
                or team
            )
        ticket = Ticket.create(
            {
                "name": email_subject or _("No subject"),
                "description": email_body or "",
                "partner_id": partner.id,
                "team_id": team.id if team else False,
                "user_id": request.env.uid,
            }
        )
        if attachments:
            attachment_vals = []
            for attachment in attachments:
                if not attachment or len(attachment) < 2:
                    continue
                filename, content = attachment[0], attachment[1]
                if not filename:
                    filename = "attachment"
                if isinstance(content, bytes):
                    raw_content = content
                else:
                    raw_content = base64.b64decode(content)
                attachment_vals.append(
                    {
                        "name": filename,
                        "raw": raw_content,
                        'res_model': 'helpdesk.ticket',
                        "res_id": ticket.id,
                    }
                )
            if attachment_vals:
                request.env["ir.attachment"].sudo().create(attachment_vals)
        payload = self._format_ticket(ticket)
        payload.update(
            {
                "partner_id": partner.id,
                "partner_image": (
                    image_data_uri(partner.avatar_128) if partner.avatar_128 else False
                ),
            }
        )
        return payload

    def _search_records(self, model, terms, limit=30):
        if model == 'helpdesk.ticket':
            domain = Domain.FALSE
            for term in terms:
                domain |= Domain("name", "ilike", term)
            return self._search_and_format_tickets(domain, limit)
        return super()._search_records(model, terms, limit)

    def _search_and_format_tickets(self, domain, limit: int = 30):
        Ticket = request.env["helpdesk.ticket"]
        tickets = Ticket.search(
            domain,
            order="close_date DESC, priority DESC",
            limit=limit,
        )
        ticket_count = Ticket.search_count(domain)
        formatted_tickets = [self._format_ticket(record) for record in tickets]
        return formatted_tickets, ticket_count

    def _format_ticket(self, ticket) -> dict:
        return {
            "id": ticket.id,
            "name": ticket.display_name,
            "stage_name": ticket.stage_id.name or False,
        }

    def _get_contact_data(self, partner, email):
        data = super()._get_contact_data(partner, email)
        Ticket = request.env["helpdesk.ticket"]
        if Ticket.has_access("create"):
            if partner:
                domain = Domain("partner_id", "child_of", partner.commercial_partner_id.id)
                tickets, ticket_count = self._search_and_format_tickets(domain, limit=30)
            else:
                tickets, ticket_count = [], 0
            data["tickets"] = tickets
            data["ticket_count"] = ticket_count
        return data

    def _mail_models_access_whitelist(self, access):
        models = super()._mail_models_access_whitelist(access)
        if (
            "helpdesk.ticket" not in models
            and request.env["helpdesk.ticket"].has_access(access)
        ):
            models.append("helpdesk.ticket")
        return models

    def _translation_modules_whitelist(self):
        modules = super()._translation_modules_whitelist()
        if (
            "helpdesk_mail_plugin" not in modules
            and request.env["helpdesk.ticket"].has_access("create")
        ):
            modules.append("helpdesk_mail_plugin")
        return modules
