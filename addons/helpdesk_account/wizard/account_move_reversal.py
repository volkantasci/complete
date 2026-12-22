# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command


class AccountMoveReversal(models.TransientModel):
    _inherit = "account.move.reversal"

    helpdesk_ticket_id = fields.Many2one(  # clean-room bridge
        "helpdesk.ticket",
        string="Helpdesk Ticket",
    )
    helpdesk_sale_order_id = fields.Many2one(
        "sale.order",
        string="Sales Order",
        domain="[('id', 'in', suitable_sale_order_ids)]",
    )
    move_ids = fields.Many2many(
        "account.move",
        "account_move_reversal_move",
        "reversal_id",
        "move_id",
        string="Invoices to Refund",
        domain="[('id', 'in', suitable_move_ids)]",
        compute="_compute_move_ids",
        store=True,
        readonly=False,
    )
    suitable_move_ids = fields.Many2many(
        "account.move",
        string="Suitable Invoices",
        compute="_compute_suitable_moves",
    )
    suitable_sale_order_ids = fields.Many2many(
        "sale.order",
        string="Suitable Sales Orders",
        compute="_compute_suitable_sale_orders",
    )

    def _get_suitable_so_domain(self):  # clean-room bridge
        self.ensure_one()
        ticket = self.helpdesk_ticket_id
        if not ticket:
            return [("id", "=", 0)]
        domain = [
            ("company_id", "=", self.company_id.id or ticket.company_id.id),
            ("state", "=", "sale"),
        ]
        if ticket.commercial_partner_id:
            domain.append(("partner_id", "child_of", ticket.commercial_partner_id.id))
        return domain

    def _get_suitable_move_domain(self):  # clean-room bridge
        self.ensure_one()
        ticket = self.helpdesk_ticket_id
        if not ticket:
            return [("id", "=", 0)]
        domain = [
            ("company_id", "=", self.company_id.id or ticket.company_id.id),
            ("state", "=", "posted"),
            ("move_type", "=", "out_invoice"),
        ]
        if ticket.commercial_partner_id:
            domain.append(("partner_id", "child_of", ticket.commercial_partner_id.id))
        return domain

    def _get_default_so_domain(self):
        self.ensure_one()
        return self._get_suitable_so_domain() + [
            ("invoice_ids.state", "=", "posted"),
            ("invoice_ids.move_type", "=", "out_invoice"),
        ]

    def _get_default_moves_domain(self):
        self.ensure_one()
        domain = self._get_suitable_move_domain()
        if self.helpdesk_sale_order_id:  # clean-room bridge
            domain.append(("id", "in", self.helpdesk_sale_order_id.invoice_ids.ids))
        return domain

    def _is_move_suitable(self, move):
        reversal_amount = sum(
            move.reversal_move_ids.filtered(
                lambda reversal: reversal.state in ("draft", "posted")
            ).mapped("amount_total")
        )
        return move.currency_id.compare_amounts(reversal_amount, move.amount_total) < 0

    def _get_suitable_moves(self):
        self.ensure_one()
        moves = self.env["account.move"].search(self._get_suitable_move_domain())
        return moves.filtered(lambda move: self._is_move_suitable(move))

    @api.depends("helpdesk_ticket_id", "company_id")
    def _compute_suitable_moves(self):  # clean-room bridge
        for wizard in self:
            wizard.suitable_move_ids = wizard._get_suitable_moves()

    @api.depends("helpdesk_ticket_id", "company_id", "helpdesk_sale_order_id")
    def _compute_suitable_sale_orders(self):  # clean-room bridge
        for wizard in self:
            orders = self.env["sale.order"].search(wizard._get_suitable_so_domain())
            moves = wizard._get_suitable_moves()
            wizard.suitable_sale_order_ids = orders.filtered(
                lambda order, moves=moves: bool(order.invoice_ids & moves)
            )

    @api.depends(
        "helpdesk_ticket_id",
        "helpdesk_sale_order_id",
        "suitable_move_ids",
    )
    def _compute_move_ids(self):
        for wizard in self:
            if wizard.helpdesk_ticket_id:
                domain = wizard._get_suitable_move_domain()
                if wizard.helpdesk_sale_order_id:
                    sale_order = wizard.helpdesk_sale_order_id
                    sale_order = getattr(sale_order, "_origin", False) or sale_order
                    invoice_ids = wizard._normalize_relation_ids(
                        sale_order.invoice_ids
                    )
                    domain.append(("id", "in", sorted(invoice_ids)))
                moves = self.env["account.move"].search(domain).filtered(
                    lambda move, wizard=wizard: wizard._is_move_suitable(move)
                )
                wizard.move_ids = moves
            elif wizard._origin:
                wizard.move_ids = wizard._origin.move_ids
            else:
                active_model = self.env.context.get("active_model")
                active_ids = self.env.context.get("active_ids") or []
                active_id = self.env.context.get("active_id")
                if active_model == "account.move" and (active_ids or active_id):
                    wizard.move_ids = self.env["account.move"].browse(
                        active_ids or [active_id]
                    )
                else:
                    wizard.move_ids = self.env["account.move"]

    def _normalize_relation_ids(self, records):
        normalized = set()
        for record in records:
            origin = getattr(record, "_origin", False)
            for candidate in (origin, record):
                if not candidate:
                    continue
                candidate_id = candidate.id
                if isinstance(candidate_id, int) and candidate_id:
                    normalized.add(candidate_id)
                    break
        return normalized

    def _get_default_sale_journal(self):
        self.ensure_one()
        company = self.company_id or self.env.company
        return self.env["account.journal"].search(
            [("company_id", "=", company.id), ("type", "=", "sale")], limit=1
        )

    @api.depends("move_ids")
    def _compute_journal_id(self):
        super()._compute_journal_id()
        for wizard in self:
            if not wizard.journal_id:
                wizard.journal_id = wizard._get_default_sale_journal()

    @api.constrains("journal_id", "move_ids")
    def _check_journal_type(self):
        for wizard in self:
            if not wizard.move_ids or not wizard.journal_id:
                continue
            allowed_types = wizard.move_ids.journal_id.mapped("type")
            if wizard.journal_id.type not in allowed_types:
                raise UserError(
                    _("The selected journal must match the type of the reversed entry.")
                )

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        ticket_id = self.env.context.get("default_helpdesk_ticket_id")
        if not ticket_id and self.env.context.get("active_model") == "helpdesk.ticket":
            active_ids = self.env.context.get("active_ids") or []
            active_id = self.env.context.get("active_id")
            if active_id:
                active_ids = [active_id]
            if active_ids:
                ticket_id = active_ids[0]
        if not ticket_id:
            return res
        ticket = self.env["helpdesk.ticket"].browse(ticket_id)
        if not ticket.exists():
            return res
        company = ticket.company_id or self.env.company
        if "helpdesk_ticket_id" in fields_list:
            res["helpdesk_ticket_id"] = ticket.id
        if "company_id" in fields_list:
            res["company_id"] = company.id
        if "reason" in fields_list:
            res["reason"] = _("Refund for ticket %s (ID %s)") % (
                ticket.display_name,
                ticket.id,
            )
        journal = self.env["account.journal"].search(
            [("company_id", "=", company.id), ("type", "=", "sale")], limit=1
        )
        if journal and "journal_id" in fields_list:
            res["journal_id"] = journal.id
        temp = self.new(
            {
                "helpdesk_ticket_id": ticket.id,
                "company_id": company.id,
                **(
                    {"product_id": False}
                    if "product_id" in self._fields
                    else {}
                ),
            }
        )
        suitable_moves = temp._get_suitable_moves()
        orders = self.env["sale.order"].search(
            temp._get_default_so_domain(), order="date_order desc, id desc"
        )
        sale_order = orders.filtered(lambda order: bool(order.invoice_ids & suitable_moves))[:1]
        if sale_order:
            if "helpdesk_sale_order_id" in fields_list:
                res["helpdesk_sale_order_id"] = sale_order.id
            if "move_ids" in fields_list:
                res["move_ids"] = [
                    Command.set((suitable_moves & sale_order.invoice_ids).ids)
                ]
        return res

    def _prepare_default_reversal(self, move):
        values = super()._prepare_default_reversal(move)
        if self.helpdesk_ticket_id:
            values["ticket_id"] = self.helpdesk_ticket_id.id
        return values

    def reverse_moves(self, is_modify=False):
        self.ensure_one()
        ticket = self.helpdesk_ticket_id
        if not self.move_ids:
            action = self.env["ir.actions.actions"]._for_xml_id(
                "account.action_move_out_refund_type"
            )
            journal = self.journal_id or self._get_default_sale_journal()
            context = {
                "default_move_type": "out_refund",
                "default_journal_id": journal.id if journal else False,
                "default_date": fields.Date.to_string(self.date) if self.date else False,
                "default_ref": self.reason or False,
            }
            if ticket:
                context.update(
                    {
                        "default_partner_id": ticket.partner_id.id,
                        "default_ticket_id": ticket.id,
                        "default_invoice_origin": ticket.display_name,
                    }
                )
            action.update(
                {
                    "name": _("Refund"),
                    "view_mode": "form",
                    "views": [(False, "form")],
                    "res_id": False,
                    "domain": [],
                    "context": context,
                }
            )
            return action
        action = super().reverse_moves(is_modify=is_modify)
        if ticket and self.new_move_ids:
            ticket.sudo().write(
                {"invoice_ids": [Command.link(move.id) for move in self.new_move_ids]}
            )
            for move in self.new_move_ids:
                if not move.ticket_id:
                    move.sudo().write({"ticket_id": ticket.id})
        return action
