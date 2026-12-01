# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class RatingRating(models.Model):
    _inherit = "rating.rating"

    ticket_id = fields.Many2one(
        comodel_name="helpdesk.ticket",
        string="Ticket",
        compute="_compute_ticket_id",
        search="_search_ticket_id",
        store=False,
    )

    @api.depends("res_model", "res_id")
    def _compute_ticket_id(self):
        Ticket = self.env["helpdesk.ticket"]
        ticket_ratings = self.filtered(lambda r: r.res_model == "helpdesk.ticket" and r.res_id)
        existing_ids = set(
            Ticket.sudo().search([("id", "in", ticket_ratings.mapped("res_id"))]).ids
        )
        for rating in self:
            if rating.res_model == "helpdesk.ticket" and rating.res_id in existing_ids:
                rating.ticket_id = rating.res_id
            else:
                rating.ticket_id = False

    def _search_ticket_id(self, operator, value):
        Ticket = self.env["helpdesk.ticket"]

        # Odoo 20 normalizes ('ticket_id', '!=', False) to ('ticket_id', 'not in', {False})
        is_bool_check = isinstance(value, bool)
        if not is_bool_check and operator in ("in", "not in") and hasattr(value, "__iter__"):
            items = list(value)
            if len(items) == 1 and isinstance(items[0], bool):
                is_bool_check = True
                value = items[0]
                operator = "=" if operator == "in" else "!="

        if is_bool_check:
            accessible_ids = Ticket.search([]).ids
            want_present = (operator != "=" and not value) or (operator == "=" and value)
            if want_present:
                return [
                    ("res_model", "=", "helpdesk.ticket"),
                    ("res_id", "in", accessible_ids),
                ]
            return [
                "|",
                ("res_model", "!=", "helpdesk.ticket"),
                ("res_id", "not in", accessible_ids),
            ]

        if operator in ("in", "not in"):
            raw = (
                list(value)
                if hasattr(value, "__iter__") and not isinstance(value, (str, bytes))
                else [value]
            )
            ticket_ids = [int(v) for v in raw if isinstance(v, int) and not isinstance(v, bool)]
            if operator == "in":
                return [("res_model", "=", "helpdesk.ticket"), ("res_id", "in", ticket_ids)]
            return [
                "|",
                ("res_model", "!=", "helpdesk.ticket"),
                ("res_id", "not in", ticket_ids),
            ]

        tickets = Ticket.search([("display_name", operator, value)])
        return [("res_model", "=", "helpdesk.ticket"), ("res_id", "in", tickets.ids)]
