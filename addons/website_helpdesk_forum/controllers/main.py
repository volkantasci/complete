# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import werkzeug.exceptions
from odoo import http
from odoo.addons.website_helpdesk.controllers.main import HelpdeskCenterController, _plain_excerpt
from odoo.http import request


class WebsiteForumHelpdesk(HelpdeskCenterController):
    def _sitemap_helpdesk_forums(env, rule, qs):
        site = env.website or env["website"].sudo().search([], limit=1)
        slug_fn = env["ir.http"]._slug
        teams = (
            env["helpdesk.team"]
            .sudo()
            .search(
                [
                    ("use_website_helpdesk_form", "=", True),
                    ("use_website_helpdesk_forum", "=", True),
                    ("is_published", "=", True),
                    ("active", "=", True),
                    "|",
                    ("website_id", "=", site.id),
                    ("website_id", "=", False),
                ]
            )
        )
        for team in teams:
            site_forums = team.website_forum_ids.filtered(
                lambda f: not f.website_id or f.website_id.id == site.id
            )
            loc = (
                f"/forum/{slug_fn(site_forums[0])}"
                if len(site_forums) == 1
                else f"{team.website_url}/forums"
            )
            if not qs or qs.lower() in loc.lower():
                yield {"loc": loc}

    def _get_helpdesk_forums_render_values(self, team, forums) -> dict:
        return {
            "forums": forums,
            "team": team,
            "main_object": team,
        }

    @http.route(
        '/helpdesk/<model("helpdesk.team"):team>/forums',
        type="http",
        auth="public",
        website=True,
        sitemap=_sitemap_helpdesk_forums,
    )
    def helpdesk_forums(self, team, **kwargs):
        team_rec = team.sudo()
        if not self._can_view_team(team_rec) or not team_rec.use_website_helpdesk_forum:
            raise werkzeug.exceptions.NotFound()
        if not team_rec.website_forum_ids:
            return request.redirect("/forum", code=302)
        site_id = request.env.website.id
        matched = team_rec.website_forum_ids.filtered(
            lambda f: not f.website_id or f.website_id.id == site_id
        )
        if not matched:
            return request.redirect("/forum", code=302)
        if len(matched) == 1:
            slug_fn = request.env["ir.http"]._slug
            return request.redirect(f"/forum/{slug_fn(matched[0])}", code=302)
        vals = self._get_helpdesk_forums_render_values(team_rec, matched)
        return request.render("website_forum.forum_all", vals)

    @http.route(
        '/forum/<model("forum.forum"):forum>/<model("forum.post"):question>/get-forum-data',
        type="jsonrpc",
        auth="user",
        website=True,
    )
    def forum_question_ticket_data(self, forum, question, **kwargs):
        if not request.env.user.has_group("helpdesk.group_helpdesk_user"):
            raise werkzeug.exceptions.Forbidden()
        site_id = request.env.website.id
        teams = (
            request.env["helpdesk.team"]
            .sudo()
            .search(
                [
                    ("active", "=", True),
                    ("use_website_helpdesk_forum", "=", True),
                    "|",
                    ("website_forum_ids", "=", False),
                    ("website_forum_ids", "in", [forum.id]),
                    "|",
                    ("website_id", "=", site_id),
                    ("website_id", "=", False),
                ],
                order="sequence asc, id asc",
            )
        )
        partner = question.create_uid.partner_id
        return {
            "partner_id": partner.id if partner else False,
            "partner_name": partner.name if partner else "",
            "title": question.name or "",
            "content": question.content or "",
            "teams": [{"id": t.id, "name": t.display_name} for t in teams],
        }

    def _format_search_results(self, search_type: str, records, options: dict) -> list[dict]:
        rows = super()._format_search_results(search_type, records, options)
        if records._name != "forum.post":
            return rows
        slug_fn = request.env["ir.http"]._slug
        qweb = request.env["ir.qweb"]
        for post in records.sudo():
            href = f"/forum/{slug_fn(post.forum_id)}/{slug_fn(post)}"
            author = post.create_uid.partner_id
            rendered = qweb._render(
                "website_helpdesk_forum.search_result",
                {"post": post, "url": href, "excerpt": _plain_excerpt(post.content)},
            )
            score = (post.views or 0) + (post.vote_count or 0) + (post.favourite_count or 0)
            rows.append(
                {
                    "model": "forum.post",
                    "res_id": post.id,
                    "name": post.name or "",
                    "url": href,
                    "icon": "forum",
                    "avatar_url": f"/web/image/res.partner/{author.id}/avatar_128"
                    if author and author.sudo().image_128
                    else "",
                    "tags": [(t.name or "").lower() for t in post.tag_ids],
                    "score": score,
                    "rendered_html": rendered,
                }
            )
        return rows
