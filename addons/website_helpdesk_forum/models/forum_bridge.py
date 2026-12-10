# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from markupsafe import Markup
from odoo import Command, api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

TEAM_FORUM_REL = "forum_forum_helpdesk_team_rel"
FORUM_MODEL = "forum.forum"
POST_MODEL = "forum.post"
TEAM_MODEL = "helpdesk.team"
TICKET_MODEL = "helpdesk.ticket"
WIZARD_MODEL = "helpdesk.ticket.select.forum.wizard"


class HelpdeskTeamForumBridge(models.Model):
    _inherit = TEAM_MODEL

    website_forum_ids = fields.Many2many(
        comodel_name=FORUM_MODEL,
        relation=TEAM_FORUM_REL,
        column1="helpdesk_team_id",
        column2="forum_forum_id",
        string="Forums",
    )
    show_knowledge_base_forum = fields.Boolean(
        string="Display Community Forum Card",
        compute="_compute_show_knowledge_base_forum",
    )
    top_forum_posts = fields.Many2many(
        comodel_name=POST_MODEL,
        string="Highlighted Forum Questions",
        compute="_compute_top_forum_posts",
    )

    def _get_knowledge_base_fields(self) -> list[str]:
        return [*super()._get_knowledge_base_fields(), "show_knowledge_base_forum"]

    @api.depends("use_website_helpdesk_forum", "website_forum_ids")
    def _compute_show_knowledge_base_forum(self):
        forum_env = self.env[FORUM_MODEL]
        has_any_forum = bool(forum_env.has_access("read") and forum_env.search_count([], limit=1))
        for rec in self:
            if not rec.use_website_helpdesk_forum:
                rec.show_knowledge_base_forum = False
            elif rec.website_forum_ids:
                readable = forum_env.search_count(
                    [("id", "in", rec.website_forum_ids.ids)], limit=1
                )
                rec.show_knowledge_base_forum = bool(readable)
            else:
                rec.show_knowledge_base_forum = has_any_forum

    @api.depends("use_website_helpdesk_form", "show_knowledge_base_forum")
    def _compute_show_knowledge_base(self):
        super()._compute_show_knowledge_base()

    @api.depends("website_forum_ids", "use_website_helpdesk_forum")
    def _compute_top_forum_posts(self):
        post_env = self.env[POST_MODEL]
        for rec in self:
            if not rec.use_website_helpdesk_forum:
                rec.top_forum_posts = post_env
                continue
            dom = [("parent_id", "=", False), ("state", "=", "active"), ("active", "=", True)]
            if rec.website_forum_ids:
                dom.append(("forum_id", "in", rec.website_forum_ids.ids))
            rec.top_forum_posts = post_env.search(
                dom, order="vote_count desc, last_activity_date desc, id desc", limit=5
            )

    def _ensure_help_center_is_activated(self):
        self.ensure_one()
        if not self.use_website_helpdesk_forum:
            raise UserError(
                self.env._("Enable Community Forum on team '%s' before linking posts.", self.name)
            )

    def _helpcenter_filter_types(self) -> dict[str, str]:
        mapping = super()._helpcenter_filter_types()
        if self.show_knowledge_base_forum:
            mapping["forum_posts_only"] = self.env._("Community")
        return mapping

    def _helpcenter_filter_tags(self, search_type=None) -> list[str]:
        collected = list(super()._helpcenter_filter_tags(search_type=search_type))
        if self.show_knowledge_base_forum and search_type in (None, "", "forum_posts_only"):
            dom = [("posts_count", ">", 0)]
            if self.website_forum_ids:
                dom.append(("forum_id", "in", self.website_forum_ids.ids))
            tag_recs = (
                self.env["forum.tag"].sudo().search(dom, order="posts_count desc, id asc", limit=20)
            )
            for tag_rec in tag_recs:
                low = (tag_rec.name or "").strip().lower()
                if low and low not in collected:
                    collected.append(low)
        return collected[:20]


class HelpdeskTicketForumBridge(models.Model):
    _inherit = TICKET_MODEL

    forum_post_ids = fields.Many2many(
        comodel_name=POST_MODEL,
        string="Linked Forum Questions",
        copy=False,
    )
    forum_post_count = fields.Integer(
        string="Forum Posts",
        compute="_compute_forum_post_count",
    )
    use_website_helpdesk_forum = fields.Boolean(
        related="team_id.use_website_helpdesk_forum",
        readonly=True,
    )
    can_share_forum = fields.Boolean(
        string="Can Publish to Forum",
        compute="_compute_can_share_forum",
    )

    @api.depends("forum_post_ids", "forum_post_ids.can_view")
    def _compute_forum_post_count(self):
        for rec in self:
            rec.forum_post_count = len(rec.forum_post_ids.filtered("can_view"))

    @api.depends("use_website_helpdesk_forum")
    def _compute_can_share_forum(self):
        any_forum = bool(self.env[FORUM_MODEL].sudo().search_count([], limit=1))
        for rec in self:
            rec.can_share_forum = bool(rec.use_website_helpdesk_forum and any_forum)

    def action_share_ticket_on_forum(self) -> dict:
        self.ensure_one()
        self.team_id._ensure_help_center_is_activated()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Share on Forum"),
            "res_model": WIZARD_MODEL,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
            "context": {
                "default_ticket_id": self.id,
                "active_ticket_id": self.id,
            },
        }

    def action_open_forum_posts(self) -> dict:
        self.ensure_one()
        self.team_id._ensure_help_center_is_activated()
        readable = self.forum_post_ids.filtered("can_view")
        if not readable:
            raise UserError(self.env._("No readable forum posts are attached to this ticket."))
        if len(readable) == 1:
            return readable.open_forum_post()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Forum Posts"),
            "res_model": POST_MODEL,
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": [("id", "in", readable.ids)],
            "context": {"create": False},
        }


class ForumHelpdeskBridge(models.Model):
    _inherit = FORUM_MODEL

    helpdesk_team_ids = fields.Many2many(
        comodel_name=TEAM_MODEL,
        relation=TEAM_FORUM_REL,
        column1="forum_forum_id",
        column2="helpdesk_team_id",
        string="Helpdesk Teams",
    )
    helpdesk_team_count = fields.Integer(
        string="Helpdesk Team Count",
        compute="_compute_helpdesk_team_count",
    )
    filter_for_helpdesk_wizard = fields.Boolean(
        string="Restrict to Ticket Team Forums",
        store=False,
        search="_search_filter_for_helpdesk_wizard",
    )

    @api.depends("helpdesk_team_ids")
    def _compute_helpdesk_team_count(self):
        for rec in self:
            rec.helpdesk_team_count = len(rec.sudo().helpdesk_team_ids)

    @api.model
    def _search_filter_for_helpdesk_wizard(self, operator, value):
        ticket_id = self.env.context.get("active_ticket_id") or self.env.context.get(
            "default_ticket_id"
        )
        if not ticket_id:
            return []
        ticket = self.env[TICKET_MODEL].browse(int(ticket_id)).exists()
        team_forums = (
            ticket.team_id.website_forum_ids if ticket and ticket.team_id else self.browse()
        )
        if not team_forums:
            return []
        vals = set(value) if isinstance(value, (list, tuple, set)) else {value}
        positive = (operator in ("=", "in") and True in vals) or (
            operator in ("!=", "not in") and False in vals
        )
        return [("id", "in", team_forums.ids)] if positive else [("id", "not in", team_forums.ids)]

    def action_open_helpdesk_team(self) -> dict:
        self.ensure_one()
        teams = self.helpdesk_team_ids
        if len(teams) == 1:
            return {
                "type": "ir.actions.act_window",
                "name": teams.name,
                "res_model": TEAM_MODEL,
                "res_id": teams.id,
                "view_mode": "form",
                "views": [(False, "form")],
            }
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Helpdesk Teams"),
            "res_model": TEAM_MODEL,
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": [("id", "in", teams.ids)],
            "context": {"default_website_forum_ids": [Command.link(self.id)]},
        }

    @api.model
    def create_ticket(self, post_id: int, data: dict) -> dict:
        self.env[TICKET_MODEL].check_access("create")
        question = self.env[POST_MODEL].browse(int(post_id)).exists()
        if not question:
            raise UserError(self.env._("The selected forum question could not be found."))
        team_id = int((data or {}).get("team_id") or 0)
        team = self.env[TEAM_MODEL].browse(team_id).exists()
        if not team:
            raise UserError(self.env._("Choose a Helpdesk Team before creating a ticket."))
        title = ((data or {}).get("name") or question.name or "").strip()
        partner = question.create_uid.partner_id
        ticket = self.env[TICKET_MODEL].create(
            {
                "name": title,
                "description": (data or {}).get("description") or question.content or "",
                "team_id": team.id,
                "partner_id": partner.id if partner else False,
                "forum_post_ids": [Command.link(question.id)],
            }
        )
        question.sudo().write({"ticket_id": ticket.id})
        slug_fn = self.env["ir.http"]._slug
        post_href = f"/forum/{slug_fn(question.forum_id)}/{slug_fn(question)}"
        note = Markup('<p>%s <a href="%s">%s</a></p>') % (
            self.env._("Escalated from forum discussion:"),
            post_href,
            question.name,
        )
        ticket.message_post(body=note, subtype_xmlid="mail.mt_note")
        return {
            "ticket_id": ticket.id,
            "ticket_ref": ticket.ticket_ref or str(ticket.id),
            "url": f"/odoo/all-tickets/{ticket.id}",
        }


class ForumPostHelpdeskBridge(models.Model):
    _inherit = POST_MODEL

    ticket_id = fields.Many2one(
        comodel_name=TICKET_MODEL,
        string="Linked Ticket",
        ondelete="set null",
        copy=False,
    )
    show_ticket = fields.Boolean(
        string="Display Linked Ticket Action",
        compute="_compute_show_ticket",
    )

    @api.depends("ticket_id")
    def _compute_show_ticket(self):
        can_read_model = self.env[TICKET_MODEL].has_access("read")
        for rec in self:
            rec.show_ticket = bool(
                can_read_model
                and rec.ticket_id
                and bool(
                    self.env[TICKET_MODEL].search_count([("id", "=", rec.ticket_id.id)], limit=1)
                )
            )

    def open_forum_post(self) -> dict:
        self.ensure_one()
        slug_fn = self.env["ir.http"]._slug
        return {
            "type": "ir.actions.act_url",
            "url": f"/forum/{slug_fn(self.forum_id)}/{slug_fn(self)}",
            "target": "new",
        }

    @api.model
    def _search_get_detail(self, website, order, options):
        detail = super()._search_get_detail(website, order, options)
        team_id = (options or {}).get("helpdesk")
        if not team_id:
            return detail
        team = self.env[TEAM_MODEL].sudo().browse(int(team_id)).exists()
        extra = [("active", "=", True), ("state", "=", "active"), ("parent_id", "=", False)]
        if team and team.website_forum_ids:
            extra.append(("forum_id", "in", team.website_forum_ids.ids))
        max_date = options.get("max_date")
        if max_date:
            extra.append(("create_date", ">=", fields.Datetime.to_string(max_date)))
        tag = (options.get("tag") or "").strip()
        if tag:
            extra.append(("tag_ids.name", "=ilike", tag))
        base_dom = detail.get("base_domain") or []
        base_dom.append(Domain(extra))
        detail["base_domain"] = base_dom
        fields_list = list(detail.get("search_fields") or [])
        if "tag_ids.name" not in fields_list:
            fields_list.append("tag_ids.name")
        detail["search_fields"] = fields_list
        return detail


class WebsiteForumHelpdeskSearch(models.Model):
    _inherit = "website"

    def _search_get_details(self, search_type, order, options):
        details = super()._search_get_details(search_type, order, options)
        if search_type == "forum_posts_only":
            details.append(self.env["forum.post"]._search_get_detail(self, order, options))
        return details
