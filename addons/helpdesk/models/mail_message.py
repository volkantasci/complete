# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class MailMessage(models.Model):
    _inherit = "mail.message"

    @api.model_create_multi
    def create(self, vals_list):
        messages = super().create(vals_list)
        comment_subtype = self.env.ref("mail.mt_comment", raise_if_not_found=False)
        if not comment_subtype:
            return messages
        ticket_msgs = messages.filtered(
            lambda m: m.model == "helpdesk.ticket" and m.res_id and m.subtype_id == comment_subtype
        )
        if not ticket_msgs:
            return messages

        Ticket = self.env["helpdesk.ticket"].sudo()
        for msg in ticket_msgs:
            ticket = Ticket.browse(msg.res_id).exists()
            if not ticket or ticket.fold:
                continue
            author = msg.author_id
            author_users = author.user_ids if author else self.env["res.users"]
            is_internal_agent = bool(author_users and any(not u.share for u in author_users))
            is_customer_side = not is_internal_agent or (
                ticket.partner_id
                and author
                and author == ticket.partner_id
                and not is_internal_agent
            )
            msg_dt = msg.date or fields.Datetime.now()

            if is_customer_side:
                if not ticket.oldest_unanswered_customer_message_date:
                    ticket.write({"oldest_unanswered_customer_message_date": msg_dt})
                else:
                    ticket.write({"write_date": msg_dt})
            elif is_internal_agent:
                if ticket.oldest_unanswered_customer_message_date:
                    start_dt = ticket.oldest_unanswered_customer_message_date
                    calendar = (
                        ticket.team_id.resource_calendar_id
                        or ticket.company_id.resource_calendar_id
                    )
                    if calendar and msg_dt > start_dt:
                        elapsed = calendar.get_work_hours_count(
                            start_dt, msg_dt, compute_leaves=True
                        )
                    else:
                        elapsed = max(0.0, (msg_dt - start_dt).total_seconds() / 3600.0)
                    new_count = (ticket.answered_customer_message_count or 0) + 1
                    new_total = (ticket.total_response_hours or 0.0) + elapsed
                    patch = {
                        "oldest_unanswered_customer_message_date": False,
                        "answered_customer_message_count": new_count,
                        "total_response_hours": new_total,
                        "avg_response_hours": new_total / new_count,
                    }
                    if new_count == 1:
                        patch["first_response_hours"] = elapsed
                    ticket.write(patch)
                else:
                    ticket.write({"write_date": msg_dt})
        return messages
