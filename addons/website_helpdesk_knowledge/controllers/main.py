# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import werkzeug.exceptions
from odoo import http
from odoo.addons.website_helpdesk.controllers.main import HelpdeskCenterController, _plain_excerpt
from odoo.http import request


class WebsiteKnowledgeHelpdesk(HelpdeskCenterController):
    @http.route(
        '/helpdesk/<model("helpdesk.team"):team>/knowledge/home',
        type="http",
        auth="public",
        website=True,
    )
    def helpdesk_knowledge_home(self, team, **kwargs):
        team_rec = team.sudo()
        if not self._can_view_team(team_rec) or not team_rec.use_website_helpdesk_knowledge:
            raise werkzeug.exceptions.NotFound()
        root = team_rec.website_article_id
        if root and root.website_published:
            return request.redirect(root.website_url or f"/knowledge/article/{root.id}", code=302)
        return request.redirect("/knowledge/home", code=302)

    def _format_search_results(self, search_type: str, records, options: dict) -> list[dict]:
        rows = super()._format_search_results(search_type, records, options)
        if records._name != "knowledge.article":
            return rows
        qweb = request.env["ir.qweb"]
        for art in records:
            href = art.website_url or f"/knowledge/article/{art.id}"
            rendered = qweb._render(
                "website_helpdesk_knowledge.search_result",
                {"article": art, "url": href, "excerpt": _plain_excerpt(art.body)},
            )
            rows.append(
                {
                    "model": "knowledge.article",
                    "res_id": art.id,
                    "name": art.name or "",
                    "url": href,
                    "icon": "description",
                    "avatar_url": "",
                    "tags": [],
                    "score": 0.0,
                    "rendered_html": rendered,
                }
            )
        return rows
