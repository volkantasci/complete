# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import werkzeug.exceptions
from odoo import http
from odoo.addons.website_helpdesk.controllers.main import HelpdeskCenterController, _plain_excerpt
from odoo.http import request


class WebsiteSlidesHelpdesk(HelpdeskCenterController):
    def _sitemap_helpdesk_slides(env, rule, qs):
        site = env.website or env["website"].sudo().search([], limit=1)
        slug_fn = env["ir.http"]._slug
        teams = (
            env["helpdesk.team"]
            .sudo()
            .search(
                [
                    ("use_website_helpdesk_form", "=", True),
                    ("use_website_helpdesk_slides", "=", True),
                    ("is_published", "=", True),
                    ("active", "=", True),
                    "|",
                    ("website_id", "=", site.id),
                    ("website_id", "=", False),
                ]
            )
        )
        for team in teams:
            linked = team.website_slide_channel_ids
            loc = (
                f"/slides/{slug_fn(linked[0])}"
                if len(linked) == 1
                else f"{team.website_url}/slides"
            )
            if not qs or qs.lower() in loc.lower():
                yield {"loc": loc}

    @http.route(
        '/helpdesk/<model("helpdesk.team"):team>/slides',
        type="http",
        auth="public",
        website=True,
        sitemap=_sitemap_helpdesk_slides,
    )
    def helpdesk_slides_catalog(self, team, **kwargs):
        team_rec = team.sudo()
        if not self._can_view_team(team_rec) or not team_rec.use_website_helpdesk_slides:
            raise werkzeug.exceptions.NotFound()
        courses = team_rec.website_slide_channel_ids.filtered(lambda c: c.is_published and c.active)
        if not courses:
            return request.redirect("/slides", code=302)
        if len(courses) == 1:
            slug_fn = request.env["ir.http"]._slug
            return request.redirect(f"/slides/{slug_fn(courses[0])}", code=302)
        return request.render(
            "website_helpdesk_slides.helpdesk_courses",
            {"team": team_rec, "channels": courses, "main_object": team_rec},
        )

    def _format_search_results(self, search_type: str, records, options: dict) -> list[dict]:
        rows = super()._format_search_results(search_type, records, options)
        slug_fn = request.env["ir.http"]._slug
        qweb = request.env["ir.qweb"]
        if records._name == "slide.slide":
            for slide in records.sudo():
                href = slide.website_url or f"/slides/slide/{slug_fn(slide)}"
                rendered = qweb._render(
                    "website_helpdesk_slides.search_result",
                    {"slide": slide, "url": href, "excerpt": _plain_excerpt(slide.description)},
                )
                score = (
                    (slide.total_views or 0)
                    + (slide.comments_count or 0)
                    + (slide.likes or 0)
                    - (slide.dislikes or 0)
                )
                rows.append(
                    {
                        "model": "slide.slide",
                        "res_id": slide.id,
                        "name": slide.name or "",
                        "url": href,
                        "icon": "school",
                        "avatar_url": "",
                        "tags": [(t.name or "").lower() for t in slide.tag_ids],
                        "score": score,
                        "rendered_html": rendered,
                    }
                )
        elif records._name == "slide.channel":
            for channel in records.sudo():
                href = channel.website_url or f"/slides/{slug_fn(channel)}"
                rendered = qweb._render(
                    "website_helpdesk_slides.channel_search_result",
                    {
                        "channel": channel,
                        "url": href,
                        "excerpt": _plain_excerpt(channel.description_short or channel.description),
                    },
                )
                score = (channel.total_views or 0) + (channel.total_votes or 0)
                rows.append(
                    {
                        "model": "slide.channel",
                        "res_id": channel.id,
                        "name": channel.name or "",
                        "url": href,
                        "icon": "school",
                        "avatar_url": "",
                        "tags": [(t.name or "").lower() for t in channel.tag_ids],
                        "score": score,
                        "rendered_html": rendered,
                    }
                )
        return rows
