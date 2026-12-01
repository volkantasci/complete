# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, fields, models
from odoo.exceptions import ValidationError


class ResPartner(models.Model):
    _inherit = "res.partner"

    ticket_count = fields.Integer(
        string="Tickets",
        compute="_calc_partner_tickets",
    )

    def _count_tickets_by_partner_id(self):
        counts = dict.fromkeys(self.ids, 0)
        if not self.ids:
            return counts
        Ticket = self.env["helpdesk.ticket"]
        for partner in self:
            counts[partner.id] = Ticket.search_count([("partner_id", "child_of", partner.id)])
        return counts

    def _calc_partner_tickets(self):
        counts = self._count_tickets_by_partner_id()
        for partner in self:
            partner.ticket_count = counts.get(partner.id, 0)

    def action_open_helpdesk_ticket(self):
        self.ensure_one()
        tickets = self.env["helpdesk.ticket"].search(
            [("partner_id", "child_of", self.id)],
            order="id desc",
        )
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "helpdesk.helpdesk_ticket_action_main_tree"
        )
        action["domain"] = [("partner_id", "child_of", self.id)]
        action["context"] = {"default_partner_id": self.id}
        if len(tickets) == 1:
            action["views"] = [(False, "form")]
            action["res_id"] = tickets.id
        return action

    def write(self, vals):
        if "company_id" in vals and vals["company_id"]:
            new_company_id = vals["company_id"]
            Ticket = self.env["helpdesk.ticket"].with_context(active_test=False).sudo()
            for partner in self:
                conflict = Ticket.search_count(
                    [
                        ("partner_id", "=", partner.id),
                        ("company_id", "!=", False),
                        ("company_id", "!=", new_company_id),
                    ]
                )
                if conflict:
                    raise ValidationError(
                        _(
                            "Cannot change the company of %(partner)s because helpdesk "
                            "tickets exist under another company.",
                            partner=partner.display_name,
                        )
                    )
        return super().write(vals)
