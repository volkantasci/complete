# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.fields import Domain

COURSE_MODEL = "slide.channel"
LESSON_MODEL = "slide.slide"
TEAM_MODEL = "helpdesk.team"
TEAM_COURSE_REL = "helpdesk_team_slide_channel_rel"


class HelpdeskTeamCourseBridge(models.Model):
    _inherit = TEAM_MODEL

    website_slide_channel_ids = fields.Many2many(
        comodel_name=COURSE_MODEL,
        relation=TEAM_COURSE_REL,
        string="Courses",
    )
    show_knowledge_base_slide_channel = fields.Boolean(
        string="Display eLearning Card",
        compute="_compute_show_knowledge_base_slide_channel",
    )
    website_top_channels = fields.Many2many(
        comodel_name=COURSE_MODEL,
        string="Highlighted Courses",
        compute="_compute_website_top_channels",
    )

    def _get_knowledge_base_fields(self) -> list[str]:
        return [*super()._get_knowledge_base_fields(), "show_knowledge_base_slide_channel"]

    def _visible_courses_domain(self) -> list:
        self.ensure_one()
        user = self.env.user
        vis_dom = [("visibility", "=", "public")]
        if not user._is_public():
            vis_dom = [
                "|",
                ("visibility", "in", ("public", "connected")),
                "&",
                ("visibility", "=", "members"),
                ("partner_ids", "in", [user.partner_id.id]),
            ]
        dom = [("is_published", "=", True), ("active", "=", True), *vis_dom]
        if self.website_slide_channel_ids:
            dom.append(("id", "in", self.website_slide_channel_ids.ids))
        return dom

    @api.depends("use_website_helpdesk_slides", "website_slide_channel_ids")
    def _compute_show_knowledge_base_slide_channel(self):
        course_env = self.env[COURSE_MODEL]
        for rec in self:
            if not rec.use_website_helpdesk_slides or not course_env.has_access("read"):
                rec.show_knowledge_base_slide_channel = False
                continue
            dom = (
                [("id", "in", rec.website_slide_channel_ids.ids)]
                if rec.website_slide_channel_ids
                else []
            )
            rec.show_knowledge_base_slide_channel = bool(course_env.search_count(dom, limit=1))

    @api.depends("use_website_helpdesk_form", "show_knowledge_base_slide_channel")
    def _compute_show_knowledge_base(self):
        super()._compute_show_knowledge_base()

    @api.depends("use_website_helpdesk_slides", "website_slide_channel_ids")
    def _compute_website_top_channels(self):
        course_env = self.env[COURSE_MODEL].sudo()
        for rec in self:
            if not rec.use_website_helpdesk_slides:
                rec.website_top_channels = course_env.browse()
                continue
            rec.website_top_channels = course_env.search(
                rec._visible_courses_domain(),
                order="total_views desc, id desc",
                limit=5,
            )

    def _helpcenter_filter_types(self) -> dict[str, str]:
        mapping = super()._helpcenter_filter_types()
        if self.show_knowledge_base_slide_channel:
            mapping["slides"] = self.env._("Courses")
        return mapping

    def _helpcenter_filter_tags(self, search_type=None) -> list[str]:
        collected = list(super()._helpcenter_filter_tags(search_type=search_type))
        if self.show_knowledge_base_slide_channel and search_type in (None, "", "slides"):
            for tag_model in ("slide.channel.tag", "slide.tag"):
                if tag_model not in self.env:
                    continue
                for trec in self.env[tag_model].sudo().search([], limit=20):
                    low = (trec.name or "").strip().lower()
                    if low and low not in collected:
                        collected.append(low)
        return collected[:20]


class SlideChannelHelpdeskBridge(models.Model):
    _inherit = COURSE_MODEL

    helpdesk_team_ids = fields.Many2many(
        comodel_name=TEAM_MODEL,
        relation=TEAM_COURSE_REL,
        string="Helpdesk Teams",
    )
    helpdesk_team_count = fields.Integer(
        string="Helpdesk Teams Count",
        compute="_compute_helpdesk_team_count",
    )

    @api.depends("helpdesk_team_ids")
    def _compute_helpdesk_team_count(self):
        for rec in self:
            rec.helpdesk_team_count = len(rec.sudo().helpdesk_team_ids)

    def action_view_helpdesk_teams(self) -> dict:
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
            "view_mode": "list,form,kanban",
            "views": [(False, "list"), (False, "form"), (False, "kanban")],
            "domain": [("id", "in", teams.ids)],
        }

    @api.model
    def _search_get_detail(self, website, order, options):
        detail = super()._search_get_detail(website, order, options)
        team_id = (options or {}).get("helpdesk")
        if not team_id:
            return detail
        team = self.env[TEAM_MODEL].sudo().browse(int(team_id)).exists()
        extra = [("is_published", "=", True)]
        if team and team.website_slide_channel_ids:
            extra.append(("id", "in", team.website_slide_channel_ids.ids))
        max_date = options.get("max_date")
        if max_date:
            extra.append(("create_date", ">=", fields.Datetime.to_string(max_date)))
        tag = (options.get("tag") or "").strip()
        if tag:
            extra.append(("tag_ids.name", "=ilike", tag))
        base_dom = list(detail.get("base_domain") or [])
        base_dom.append(Domain(extra))
        detail["base_domain"] = base_dom
        return detail


class SlideLessonHelpdeskBridge(models.Model):
    _inherit = LESSON_MODEL

    @api.model
    def _search_get_detail(self, website, order, options):
        detail = super()._search_get_detail(website, order, options)
        team_id = (options or {}).get("helpdesk")
        if not team_id:
            return detail
        team = self.env[TEAM_MODEL].sudo().browse(int(team_id)).exists()
        extra = [("is_category", "=", False), ("is_published", "=", True)]
        if team and team.website_slide_channel_ids:
            extra.append(("channel_id", "in", team.website_slide_channel_ids.ids))
        max_date = options.get("max_date")
        if max_date:
            extra.append(("date_published", ">=", fields.Datetime.to_string(max_date)))
        tag = (options.get("tag") or "").strip()
        if tag:
            extra.extend(
                ["|", ("tag_ids.name", "=ilike", tag), ("channel_id.tag_ids.name", "=ilike", tag)]
            )
        base_dom = list(detail.get("base_domain") or [])
        base_dom.append(Domain(extra))
        detail["base_domain"] = base_dom
        sfields = list(detail.get("search_fields") or [])
        for fname in ("tag_ids.name", "question_ids.question"):
            if fname not in sfields:
                sfields.append(fname)
        detail["search_fields"] = sfields
        return detail
