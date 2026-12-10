# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Domain

ARTICLE_MODEL = "knowledge.article"
TEAM_MODEL = "helpdesk.team"


class HelpdeskTeamArticleBridge(models.Model):
    _inherit = TEAM_MODEL

    website_article_id = fields.Many2one(
        comodel_name=ARTICLE_MODEL,
        string="Article",
        domain="[('website_published', '=', True), ('is_template', '=', False)]",
        ondelete="restrict",
    )
    show_knowledge_base_article = fields.Boolean(
        string="Display Knowledge Articles Card",
        compute="_compute_show_knowledge_base_article",
    )
    website_latest_articles = fields.Many2many(
        comodel_name=ARTICLE_MODEL,
        string="Featured Help Articles",
        compute="_compute_website_latest_articles",
    )

    def _get_knowledge_base_fields(self) -> list[str]:
        return [*super()._get_knowledge_base_fields(), "show_knowledge_base_article"]

    def _published_article_domain(self) -> list:
        self.ensure_one()
        dom = [
            ("active", "=", True),
            ("website_published", "=", True),
            ("is_template", "=", False),
            ("is_article_item", "=", False),
            ("name", "!=", False),
            ("name", "!=", ""),
        ]
        if self.website_article_id:
            root_id = self.website_article_id.id
            dom = [*dom, "|", ("id", "=", root_id), ("root_article_id", "=", root_id)]
        return dom

    @api.depends("use_website_helpdesk_knowledge", "website_article_id")
    def _compute_show_knowledge_base_article(self):
        art_env = self.env[ARTICLE_MODEL]
        for rec in self:
            if not rec.use_website_helpdesk_knowledge:
                rec.show_knowledge_base_article = False
                continue
            rec.show_knowledge_base_article = bool(
                art_env.search_count(rec._published_article_domain(), limit=1)
            )

    @api.depends("use_website_helpdesk_form", "show_knowledge_base_article")
    def _compute_show_knowledge_base(self):
        super()._compute_show_knowledge_base()

    @api.depends("use_website_helpdesk_knowledge", "website_article_id")
    def _compute_website_latest_articles(self):
        art_env = self.env[ARTICLE_MODEL]
        for rec in self:
            if not rec.use_website_helpdesk_knowledge:
                rec.website_latest_articles = art_env
                continue
            rec.website_latest_articles = art_env.search(
                rec._published_article_domain(),
                order="favorite_count desc, write_date desc, id desc",
                limit=5,
            )

    def _helpcenter_filter_types(self) -> dict[str, str]:
        mapping = super()._helpcenter_filter_types()
        if self.show_knowledge_base_article:
            mapping["knowledge"] = self.env._("Articles")
        return mapping


class KnowledgeArticleHelpdeskGuard(models.Model):
    _inherit = ARTICLE_MODEL

    def write(self, vals):
        guarded = (
            vals.get("website_published") is False
            or vals.get("is_published") is False
            or vals.get("active") is False
            or bool(vals.get("parent_id"))
        )
        if guarded and self.ids:
            linked = (
                self.env[TEAM_MODEL]
                .sudo()
                .with_context(active_test=False)
                .search([("website_article_id", "in", self.ids)], limit=1)
            )
            if linked:
                raise ValidationError(
                    self.env._(
                        "Articles assigned as the Help Center root for team '%s' "
                        "cannot be unpublished, archived, or nested beneath another article.",
                        linked.name,
                    )
                )
        return super().write(vals)

    def unlink(self):
        if self.ids:
            linked = (
                self.env[TEAM_MODEL]
                .sudo()
                .with_context(active_test=False)
                .search([("website_article_id", "in", self.ids)], limit=1)
            )
            if linked:
                raise ValidationError(
                    self.env._(
                        "Detach this article from Helpdesk team '%s' before deleting it.",
                        linked.name,
                    )
                )
        return super().unlink()

    @api.model
    def _search_get_detail(self, website, order, options):
        detail = super()._search_get_detail(website, order, options)
        team_id = (options or {}).get("helpdesk")
        if not team_id:
            return detail
        team = self.env[TEAM_MODEL].sudo().browse(int(team_id)).exists()
        if team and team.website_article_id:
            root_id = team.website_article_id.id
            scoped = Domain(["|", ("id", "=", root_id), ("root_article_id", "=", root_id)])
            base_dom = list(detail.get("base_domain") or [])
            base_dom.append(scoped)
            detail["base_domain"] = base_dom
        return detail
