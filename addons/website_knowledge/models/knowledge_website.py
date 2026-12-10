# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import _, api, models
from odoo.tools import html2plaintext

META_DESC_LIMIT = 180


def _plain_excerpt(html_value, limit=META_DESC_LIMIT):
    cleaned = " ".join(html2plaintext(html_value or "").split())
    return cleaned[:limit]


class KnowledgeArticleWebPublish(models.Model):
    _name = "knowledge.article"
    _inherit = [
        "knowledge.article",
        "website.published.mixin",
        "website.searchable.mixin",
    ]

    @api.depends("article_url")
    def _compute_website_url(self):
        super()._compute_website_url()
        for rec in self:
            rec.website_url = rec.article_url or f"/knowledge/article/{rec.id}"

    @api.model
    def _prepare_article_create_values(self, vals):
        prepared = super()._prepare_article_create_values(vals)
        parent_id = prepared.get("parent_id")
        if (
            parent_id
            and "website_published" not in prepared
            and "is_published" not in prepared
            and (self.env.su or not self.env.user.share)
        ):
            parent = self.sudo().browse(parent_id).exists()
            if parent and parent.website_published:
                prepared["website_published"] = True
        return prepared

    def write(self, vals):
        result = super().write(vals)
        publish_changed = "website_published" in vals or "is_published" in vals
        if publish_changed and not self.env.context.get("ignore_published_propagation"):
            flag = bool(
                vals["website_published"] if "website_published" in vals else vals["is_published"]
            )
            descendants = (
                self.with_context(active_test=False)
                .sudo()
                .search([("id", "child_of", self.ids), ("id", "not in", self.ids)])
            )
            if descendants:
                descendants.with_context(ignore_published_propagation=True).write(
                    {"website_published": flag}
                )
        return result

    @api.model
    def _get_read_domain(self):
        base_domain = super()._get_read_domain()
        return ["|", ("website_published", "=", True)] + base_domain

    def get_backend_menu_id(self):
        return self.env.ref("knowledge.knowledge_menu_root").id

    def get_website_meta(self):
        self.ensure_one()
        title = self.name or _("Knowledge Article")
        summary = _plain_excerpt(self.body)
        base_url = self.get_base_url()
        cover_url = f"{base_url}{self.cover_image_url}" if self.cover_image_url else False
        opengraph = {
            "og:type": "article",
            "og:title": title,
            "og:description": summary,
            "og:site_name": self.env.company.name or "",
            "og:url": f"{base_url}{self.website_url or ''}",
        }
        twitter = {
            "twitter:card": "summary_large_image" if cover_url else "summary",
            "twitter:title": title,
            "twitter:description": summary,
        }
        if cover_url:
            opengraph["og:image"] = cover_url
            twitter["twitter:image"] = cover_url
        return {
            "opengraph_meta": opengraph,
            "twitter_meta": twitter,
            "meta_description": summary,
        }

    def get_permission_panel_members(self):
        payload = super().get_permission_panel_members()
        base_url = (self.env["ir.config_parameter"].sudo().get_str("web.base.url") or "").rstrip(
            "/"
        )
        rel_url = self.website_url or f"/knowledge/article/{self.id}"
        payload.update(
            {
                "website_published": bool(self.website_published),
                "is_published": bool(self.is_published),
                "website_url": rel_url,
                "public_share_url": f"{base_url}{rel_url}" if base_url else rel_url,
            }
        )
        return payload

    def action_set_web_publication(self, published):
        self.ensure_one()
        self.check_access("write")
        self.write({"website_published": bool(published)})
        return self.get_permission_panel_members()

    @api.model
    def _search_get_detail(self, website, order, options):
        max_date = options.get("max_date")
        domain = [
            ("active", "=", True),
            ("is_template", "=", False),
            ("is_article_item", "=", False),
            ("website_published", "=", True),
        ]
        if max_date:
            domain.append(("create_date", ">=", max_date))
        return {
            "model": "knowledge.article",
            "base_domain": [domain],
            "search_fields": ["name", "body"],
            "fetch_fields": ["id", "name", "body", "website_url", "icon"],
            "mapping": {
                "name": {"name": "name", "type": "text", "match": True},
                "website_url": {"name": "website_url", "type": "text", "truncate": False},
                "description": {"name": "body", "type": "text", "html": True, "match": True},
            },
            "icon": "book",
            "order": "name asc, id desc",
        }


class WebsiteKnowledgeSearch(models.Model):
    _inherit = "website"

    def _get_search_scopes(self):
        scopes = super()._get_search_scopes()
        scopes["knowledge"] = {
            "label": _("Knowledge articles"),
            "url": "/website/search/knowledge",
        }
        return scopes

    def _search_get_details(self, search_type, order, options):
        details = super()._search_get_details(search_type, order, options)
        if search_type in ("all", "knowledge", "knowledge_article"):
            details.append(self.env["knowledge.article"]._search_get_detail(self, order, options))
        return details
