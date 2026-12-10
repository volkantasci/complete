# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from markupsafe import Markup
from odoo import Command, api, fields, models
from odoo.exceptions import UserError


class ShareTicketForumWizard(models.TransientModel):
    _name = "helpdesk.ticket.select.forum.wizard"
    _description = "Publish Helpdesk Ticket to Forum"

    ticket_id = fields.Many2one(comodel_name="helpdesk.ticket", string="Ticket", required=True)
    forum_id = fields.Many2one(
        comodel_name="forum.forum",
        string="Forum",
        required=True,
        domain="[('filter_for_helpdesk_wizard', '=', True)]",
    )
    title = fields.Char(string="Title", required=True)
    description = fields.Html(string="Description")
    answer_content = fields.Html(string="Answer")
    tag_ids = fields.Many2many(
        comodel_name="forum.tag",
        string="Tags",
        domain="[('forum_id', '=', forum_id)]",
    )

    @api.model
    def default_get(self, field_names):
        defaults = super().default_get(field_names)
        tid = (
            defaults.get("ticket_id")
            or self.env.context.get("active_ticket_id")
            or self.env.context.get("active_id")
        )
        if not tid:
            return defaults
        ticket = self.env["helpdesk.ticket"].browse(int(tid)).exists()
        if not ticket:
            return defaults
        forums = ticket.team_id.website_forum_ids or self.env["forum.forum"].search([], limit=1)
        picked_forum = forums[:1]
        defaults["ticket_id"] = ticket.id
        defaults.setdefault("title", ticket.name or "")
        defaults.setdefault("description", ticket.description or "")
        if picked_forum:
            defaults.setdefault("forum_id", picked_forum.id)
            wanted = {(t.name or "").strip().lower() for t in ticket.tag_ids if t.name}
            if wanted:
                ftags = self.env["forum.tag"].search([("forum_id", "=", picked_forum.id)])
                matched = ftags.filtered(lambda ft: (ft.name or "").strip().lower() in wanted)
                if matched:
                    defaults["tag_ids"] = [Command.set(matched.ids)]
        return defaults

    def _publish_question(self):
        self.ensure_one()
        if not self.forum_id:
            raise UserError(self.env._("Select a destination forum before publishing."))
        self.ticket_id.team_id._ensure_help_center_is_activated()
        post_env = self.env["forum.post"]
        question = post_env.create(
            {
                "forum_id": self.forum_id.id,
                "name": self.title,
                "content": self.description or "",
                "tag_ids": [Command.set(self.tag_ids.ids)],
                "ticket_id": self.ticket_id.id,
            }
        )
        raw_answer = (self.answer_content or "").strip()
        if raw_answer and raw_answer not in ("<p><br></p>", "<p></p>"):
            answer = post_env.create(
                {
                    "forum_id": self.forum_id.id,
                    "parent_id": question.id,
                    "content": raw_answer,
                    "is_correct": True,
                }
            )
            question.write({"has_validated_answer": True})
            answer.sudo().write({"is_correct": True})
        self.ticket_id.write({"forum_post_ids": [Command.link(question.id)]})
        slug_fn = self.env["ir.http"]._slug
        href = f"/forum/{slug_fn(self.forum_id)}/{slug_fn(question)}"
        body = Markup('<p>%s <a href="%s">%s</a></p>') % (
            self.env._("Shared this ticket on the community forum:"),
            href,
            question.name,
        )
        self.ticket_id.message_post(body=body, subtype_xmlid="mail.mt_note")
        return question

    def action_create_post(self) -> dict:
        self._publish_question()
        return {"type": "ir.actions.act_window_close"}

    def action_create_view_post(self) -> dict:
        question = self._publish_question()
        return question.open_forum_post()

    def action_confirm_selection(self) -> dict:
        return self.action_create_view_post()
