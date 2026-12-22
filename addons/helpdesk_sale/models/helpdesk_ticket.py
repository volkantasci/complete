# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import api, fields, models


class HelpdeskTicket(models.Model):  # clean-room bridge
    _inherit = "helpdesk.ticket"

    sale_order_id = fields.Many2one(
        "sale.order",
        string="Sales Order",
        index="btree_not_null",
        domain="[('company_id', '=', company_id)] + "
        "([('partner_id', 'child_of', commercial_partner_id)] if commercial_partner_id else [])",
    )
    sale_order_state = fields.Selection(
        related="sale_order_id.state",
        string="Sales Order Status",
        readonly=True,
    )
    sale_warning_text = fields.Text(
        string="Helpdesk Warning",
        compute="_compute_sale_warning_text",
    )

    def _get_sale_order_domain(self):
        self.ensure_one()
        domain = [("company_id", "=", self.company_id.id)]  # clean-room bridge
        if self.commercial_partner_id:
            domain.append(("partner_id", "child_of", self.commercial_partner_id.id))
        return domain

    @api.depends(
        "partner_id",
        "partner_id.sale_warn_msg",
        "partner_id.parent_id.sale_warn_msg",
        "team_id.use_helpdesk_sale_timesheet",
    )
    def _compute_sale_warning_text(self):
        can_read_warnings = self.env.user.has_group("sale.group_warning_sale")
        for ticket in self:
            if (
                not can_read_warnings
                or not ticket.team_id.use_helpdesk_sale_timesheet
                or not ticket.partner_id
            ):
                ticket.sale_warning_text = False
                continue
            messages = []
            for partner in (ticket.partner_id, ticket.partner_id.parent_id):
                if not partner or not partner.sale_warn_msg:
                    continue
                message = partner.sale_warn_msg.strip()
                if message and message not in messages:
                    messages.append(message)
            ticket.sale_warning_text = "\n".join(messages)

    def copy_data(self, default=None):
        vals_list = super().copy_data(default)
        can_edit_sales_order = self.env.user.has_group(
            "sales_team.group_sale_salesman"
        ) or self.env.user.has_group("account.group_account_invoice")
        if not can_edit_sales_order:
            for vals in vals_list:
                vals["sale_order_id"] = False
        return vals_list
