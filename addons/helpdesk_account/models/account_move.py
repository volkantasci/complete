# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from markupsafe import Markup
from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command


class AccountMove(models.Model):
    _inherit = "account.move"

    ticket_id = fields.Many2one(
        "helpdesk.ticket",
        string="Helpdesk Ticket",
        readonly=True,
        copy=False,
        index="btree_not_null",
    )

    def _get_helpdesk_html_link(self):
        self.ensure_one()
        href = f"/odoo/action-account.action_move_out_refund_type/{self.id}"
        return Markup('<a href="%s" data-oe-model="account.move" data-oe-id="%s">%s</a>') % (
            href,
            self.id,
            self.display_name,
        )

    def _post_helpdesk_link_messages(self):
        for move in self:
            ticket = move.ticket_id
            if not ticket:
                continue
            ticket.sudo().write({"invoice_ids": [Command.link(move.id)]})
            ticket.sudo().message_post(
                body=Markup("<p>%s %s</p>")
                % (_("A credit note was created for this ticket:"), move._get_helpdesk_html_link()),
                subtype_xmlid="helpdesk_account.mt_ticket_refund_created",
            )
            move.message_post(
                body=Markup("<p>%s %s</p>")
                % (_("Linked helpdesk ticket:"), ticket._get_html_link()),
                subtype_xmlid="mail.mt_note",
            )

    @api.model_create_multi
    def create(self, vals_list):
        moves = super(
            AccountMove,
            self.with_context(_helpdesk_credit_note_create=True),
        ).create(vals_list)
        moves = moves.with_context(_helpdesk_credit_note_create=False)
        moves.filtered(
            lambda move: move.move_type == "out_refund" and move.ticket_id
        )._post_helpdesk_link_messages()
        return moves

    def write(self, vals):
        previous_states = {move.id: move.state for move in self}
        res = super().write(vals)
        for move in self:
            if (
                not self.env.context.get("_helpdesk_credit_note_create")
                and
                move.move_type == "out_refund"
                and move.ticket_id
                and not move.invoice_line_ids
            ):
                raise UserError(
                    _(
                        "A credit note linked to a helpdesk ticket must contain "
                        "at least one invoice line."
                    )
                )
            old_state = previous_states.get(move.id)
            if (
                move.move_type == "out_refund"
                and move.ticket_id
                and move.state in ("posted", "cancel")
                and old_state != move.state
            ):
                ticket = move.ticket_id.sudo()
                if ticket.use_credit_notes:
                    state_label = dict(move._fields["state"].selection).get(
                        move.state, move.state
                    )
                    ticket.message_post(
                        body=Markup("<p>%s %s %s</p>")
                        % (
                            _("Credit note status updated to"),
                            state_label,
                            move._get_helpdesk_html_link(),
                        ),
                        subtype_xmlid="helpdesk.mt_ticket_refund_status",
                    )
        return res

    def action_view_helpdesk_ticket(self):  # clean-room bridge
        self.ensure_one()
        if not self.ticket_id:
            return False
        action = self.env["ir.actions.actions"]._for_xml_id(
            "helpdesk.helpdesk_ticket_action_main_my"
        )
        action.update(
            {
                "res_id": self.ticket_id.id,
                "view_mode": "form",
                "views": [(False, "form")],
                "domain": [],
                "context": {},
            }
        )
        return action
