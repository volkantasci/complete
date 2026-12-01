# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import random
import re
from urllib.parse import urlparse

import werkzeug.exceptions
from odoo import _
from odoo.addons.html_editor.controllers.main import HTML_Editor
from odoo.addons.web.controllers.home import Home
from odoo.addons.web.controllers.utils import is_user_internal
from odoo.addons.web_unsplash.controllers.main import Web_Unsplash
from odoo.exceptions import AccessError
from odoo.http import Controller, request, route
from odoo.tools import consteq
from werkzeug.urls import url_encode

ARTICLE_URL_RE = re.compile(r"^/(?:knowledge/article|odoo/(?:[^/]+/)*knowledge)/(\d+)(?:/|$)")


class KnowledgeController(Controller):
    def _render_portal_knowledge(self, article=None, show_resolved_threads=False):
        form_view = request.env.ref(
            "knowledge.knowledge_article_view_form", raise_if_not_found=False
        )
        session_info = request.env["ir.http"].session_info()
        session_info["knowledge_portal_mode"] = True
        session_info["knowledge_initial_article_id"] = article.id if article else False
        session_info["knowledge_form_view_id"] = form_view.id if form_view else False
        session_info["knowledge_show_resolved_threads"] = bool(show_resolved_threads)
        return request.render(
            "knowledge.knowledge_portal_view",
            {
                "session_info": session_info,
                "article": article,
                "title": article.display_name if article else _("Knowledge"),
            },
        )

    @route("/knowledge/home", type="http", auth="user", website=False)
    def knowledge_home(self, **kwargs):
        action = request.env["knowledge.article"].action_home_page()
        res_id = action.get("res_id")
        if is_user_internal(request.session.uid):
            if res_id:
                return request.redirect(f"/odoo/knowledge/{res_id}", code=303)
            return request.redirect("/odoo/knowledge/new", code=303)
        article = request.env["knowledge.article"].browse(res_id).exists() if res_id else None
        return self._render_portal_knowledge(article=article)

    @route("/knowledge/article/<int:article_id>", type="http", auth="user", website=False)
    def knowledge_article(self, article_id, show_resolved_threads=None, **kwargs):
        article = (
            request.env["knowledge.article"]
            .with_context(active_test=False)
            .browse(article_id)
            .exists()
        )
        if not article or not article.user_has_access:
            raise werkzeug.exceptions.Forbidden(_("You do not have access to this article."))
        if is_user_internal(request.session.uid):
            if show_resolved_threads:
                return request.redirect(
                    f"/odoo/action-knowledge.knowledge_article_action_form_show_resolved/{article.id}",
                    code=303,
                )
            return request.redirect(f"/odoo/knowledge/{article.id}", code=303)
        return self._render_portal_knowledge(
            article=article,
            show_resolved_threads=bool(show_resolved_threads),
        )

    @route(
        "/knowledge/article/invite/<int:member_id>/<string:invitation_hash>",
        type="http",
        auth="public",
        website=False,
    )
    def knowledge_article_invite(self, member_id, invitation_hash, **kwargs):
        member = request.env["knowledge.article.member"].sudo().browse(member_id).exists()
        if not member:
            raise werkzeug.exceptions.NotFound()
        expected_hash = member._get_invitation_hash()
        if not consteq(expected_hash, invitation_hash or ""):
            raise werkzeug.exceptions.Forbidden(
                _("This invitation link is invalid or has expired.")
            )

        article_url = f"/knowledge/article/{member.article_id.id}"
        partner = member.partner_id

        # Already logged in as invited user -> go straight to article
        if request.session.uid and request.env.user.partner_id == partner:
            return request.redirect(article_url, code=303)

        active_users = partner.user_ids.filtered(lambda u: u.active)
        if not active_users:
            partner.signup_prepare()
            signup_url = partner._get_signup_url_for_action(url=article_url).get(partner.id)
            return request.redirect(
                signup_url or f"/web/signup?{url_encode({'redirect': article_url})}", code=303
            )

        params = url_encode({"login": active_users[0].login, "redirect": article_url})
        return request.redirect(f"/web/login?{params}", code=303)

    @route("/knowledge/thread/create", type="jsonrpc", auth="user", methods=["POST"])
    def knowledge_thread_create(self, article_id, article_anchor_text="", **kwargs):
        article = request.env["knowledge.article"].browse(int(article_id)).exists()
        if not article or not article.user_has_access:
            raise AccessError(_("You do not have access to comment on this article."))
        thread = request.env["knowledge.article.thread"].create(
            {
                "article_id": article.id,
                "article_anchor_text": article_anchor_text or "",
            }
        )
        return {
            "id": thread.id,
            "article_id": article.id,
            "article_anchor_text": thread.article_anchor_text or "",
            "is_resolved": thread.is_resolved,
        }

    @route("/knowledge/thread/resolve", type="http", auth="user", methods=["GET"])
    def knowledge_thread_resolve(self, res_id=None, token=None, **kwargs):
        if not res_id or not token:
            raise werkzeug.exceptions.BadRequest()
        thread = request.env["knowledge.article.thread"].browse(int(res_id)).exists()
        if not thread or not thread.article_id.user_has_access:
            raise werkzeug.exceptions.Forbidden()
        if not consteq(thread._get_resolve_token(), token):
            raise werkzeug.exceptions.Forbidden()
        if not thread.is_resolved:
            thread.write({"is_resolved": True})
        return request.redirect(
            f"/knowledge/article/{thread.article_id.id}?show_resolved_threads=1",
            code=303,
        )

    @route(
        '/knowledge/article/<model("knowledge.article"):article>/add_random_cover',
        type="jsonrpc",
        auth="user",
        methods=["POST"],
    )
    def knowledge_add_random_cover(self, article, query=None, **kwargs):
        if request.env.user.share or not article.user_can_write:
            raise AccessError(_("You do not have permission to change this article's cover."))
        search_query = (query or article.name or "workspace nature").strip()
        try:
            response = request.env["ir.attachment"]._fetch_unsplash_images(
                query=search_query,
                orientation="landscape",
                per_page=10,
                page=1,
            )
            if not isinstance(response, dict) or response.get("error"):
                return {
                    "error": response.get("error")
                    if isinstance(response, dict)
                    else "unsplash_unavailable"
                }
            results = response.get("list") or response.get("results") or []
            if not results:
                return {"error": "no_results"}
            chosen = random.choice(results)
            img_id = chosen.get("id") or "cover"
            urls = chosen.get("urls") or {}
            img_url = urls.get("regular") or urls.get("full") or chosen.get("url")
            download_url = (chosen.get("links") or {}).get("download_location") or chosen.get(
                "download_url"
            )
            if not img_url:
                return {"error": "no_url"}
            unsplash_ctrl = Web_Unsplash()
            uploaded = unsplash_ctrl.save_unsplash_url(
                unsplashurls={img_id: {"url": img_url, "download_url": download_url}},
                query=search_query,
                res_model="knowledge.cover",
            )
            if not uploaded:
                return {"error": "upload_failed"}
            attachment_id = uploaded[0].get("id")
            cover = request.env["knowledge.cover"].create({"attachment_id": attachment_id})
            article.write({"cover_image_id": cover.id, "cover_image_position": 50.0})
            return {
                "cover_image_id": cover.id,
                "cover_image_url": cover.attachment_url,
            }
        except Exception:
            return {"error": "unsplash_unavailable"}


class KnowledgeHome(Home):
    @route(
        ["/web", "/odoo", "/odoo/<path:subpath>", "/scoped_app/<path:subpath>"],
        type="http",
        auth="none",
        readonly=Home._web_client_readonly,
    )
    def web_client(self, s_action=None, **kw):
        if request.db and request.session.uid and not is_user_internal(request.session.uid):
            path = request.httprequest.path or ""
            match = ARTICLE_URL_RE.match(path)
            if match:
                return request.redirect(f"/knowledge/article/{match.group(1)}", code=303)
            if path.rstrip("/") in (
                "/odoo/knowledge",
                "/odoo/action-knowledge.ir_actions_server_knowledge_home_page",
            ):
                return request.redirect("/knowledge/home", code=303)
        return super().web_client(s_action=s_action, **kw)


class KnowledgeHtmlEditor(HTML_Editor):
    @route("/html_editor/link_preview_internal", type="jsonrpc", auth="user", methods=["POST"])
    def link_preview_metadata_internal(self, preview_url):
        parsed = urlparse(preview_url or "")
        match = ARTICLE_URL_RE.match(parsed.path or "")
        if match:
            article_id = int(match.group(1))
            article = request.env["knowledge.article"].browse(article_id).exists()
            if article and article.user_has_access:
                result = {
                    "display_name": article.display_name,
                    "description": article.summary or "",
                }
                if article.cover_image_url:
                    result["image_url"] = article.cover_image_url
                return result
        return super().link_preview_metadata_internal(preview_url)
