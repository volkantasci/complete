# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import re
from urllib.parse import urlencode

import werkzeug.exceptions
from markupsafe import Markup
from odoo import _
from odoo.addons.knowledge.controllers.main import KnowledgeController
from odoo.addons.knowledge.controllers.portal import KnowledgePortal
from odoo.http import request, route

STRIPPED_SEARCH_KEYS = ("is_user_favorite", "root_article_id")
EMBEDDED_BLOCK_PATTERN = re.compile(
    r'(<div\b[^>]*class="[^"]*o_knowledge_behavior_type_(?:embedded_view|view_link)[^"]*"[^>]*>)(.*?)(</div>)',
    re.DOTALL,
)


def _is_public_visitor():
    return request.env.user._is_public()


def _serialize_tree_node(rec, include_parent=False):
    child_exists = bool(
        request.env["knowledge.article"]
        .sudo()
        .search_count(
            [
                ("parent_id", "=", rec.id),
                ("active", "=", True),
                ("is_template", "=", False),
                ("is_article_item", "=", False),
                ("website_published", "=", True),
            ]
        )
    )
    entry = {
        "id": rec.id,
        "icon": rec.icon or "",
        "name": rec.name or _("Untitled"),
        "has_children": child_exists,
        "url": f"/knowledge/article/{rec.id}",
    }
    if include_parent:
        entry["parent_id"] = rec.parent_id.id if rec.parent_id else False
    return entry


def _published_children_of(parent_id):
    return (
        request.env["knowledge.article"]
        .sudo()
        .search(
            [
                ("parent_id", "=", int(parent_id)),
                ("active", "=", True),
                ("is_template", "=", False),
                ("is_article_item", "=", False),
                ("website_published", "=", True),
            ],
            order="sequence asc, id asc",
        )
    )


def _ancestor_chain(article):
    chain = []
    seen = set()
    cursor = article
    while cursor and cursor.id not in seen:
        seen.add(cursor.id)
        if not cursor.active or not cursor.website_published:
            break
        chain.append(cursor)
        cursor = cursor.parent_id.sudo() if cursor.parent_id else cursor.browse()
    chain.reverse()
    return chain


def _article_has_published_hierarchy(article):
    if (
        article.parent_id
        and article.parent_id.sudo().active
        and article.parent_id.sudo().website_published
    ):
        return True
    return bool(_published_children_of(article.id))


class WebsiteKnowledgeController(KnowledgeController):
    @route("/knowledge/home", type="http", auth="public", website=True, sitemap=False)
    def knowledge_home(self, **kwargs):
        if _is_public_visitor():
            first = request.env["knowledge.article"].search(
                [
                    ("active", "=", True),
                    ("is_template", "=", False),
                    ("is_article_item", "=", False),
                    ("website_published", "=", True),
                ],
                order="parent_id nulls first, sequence asc, id asc",
                limit=1,
            )
            if not first:
                raise werkzeug.exceptions.NotFound()
            return request.redirect(f"/knowledge/article/{first.id}", code=303)
        return super().knowledge_home(**kwargs)

    @route(
        "/knowledge/article/<int:article_id>",
        type="http",
        auth="public",
        website=True,
        sitemap=False,
    )
    def knowledge_article(self, article_id, no_sidebar=None, **kwargs):
        if not _is_public_visitor():
            return super().knowledge_article(article_id, **kwargs)
        article = (
            request.env["knowledge.article"]
            .sudo()
            .with_context(active_test=False)
            .browse(article_id)
            .exists()
        )
        if not article or not article.active or article.is_template:
            raise werkzeug.exceptions.NotFound()
        if not article.website_published:
            query = urlencode({"redirect": f"/knowledge/article/{article.id}"})
            return request.redirect(f"/web/login?{query}", code=303)

        chain = _ancestor_chain(article)
        subsite_root = chain[0] if chain else article
        show_sidebar = (not bool(no_sidebar)) and _article_has_published_hierarchy(article)
        login_url = f"/web/login?{urlencode({'redirect': f'/knowledge/article/{article.id}'})}"
        return request.render(
            "website_knowledge.article_view_public",
            {
                "article": article,
                "main_object": article,
                "subsite_root": subsite_root,
                "ancestor_ids": [a.id for a in chain],
                "root_nodes": [_serialize_tree_node(subsite_root, include_parent=True)],
                "root_children": [
                    _serialize_tree_node(c, include_parent=True)
                    for c in _published_children_of(subsite_root.id)
                ],
                "show_sidebar": show_sidebar,
                "login_url": login_url,
                "page_title": article.name or _("Untitled"),
                "meta_description": article.get_website_meta().get("meta_description", ""),
                "rendered_body": Markup(article.body or ""),
            },
        )

    @route("/knowledge/public/children", type="jsonrpc", auth="public", website=True)
    def knowledge_public_children(self, article_id):
        parent = request.env["knowledge.article"].sudo().browse(int(article_id)).exists()
        if not parent or not parent.active or not parent.website_published:
            return []
        return [_serialize_tree_node(child) for child in _published_children_of(parent.id)]

    @route("/knowledge/public/article", type="jsonrpc", auth="public", website=True)
    def knowledge_public_article(self, article_id):
        article = request.env["knowledge.article"].sudo().browse(int(article_id)).exists()
        if (
            not article
            or not article.active
            or article.is_template
            or not article.website_published
        ):
            raise werkzeug.exceptions.NotFound()
        login_url = f"/web/login?{urlencode({'redirect': f'/knowledge/article/{article.id}'})}"
        html_content = request.env["ir.qweb"]._render(
            "website_knowledge.article_public_content",
            {
                "article": article,
                "login_url": login_url,
                "rendered_body": Markup(article.body or ""),
            },
        )
        return {
            "id": article.id,
            "name": article.name or _("Untitled"),
            "content": str(html_content),
        }

    @route("/knowledge/public/sidebar", type="jsonrpc", auth="public", website=True)
    def knowledge_public_sidebar(self, article_id):
        article = request.env["knowledge.article"].sudo().browse(int(article_id)).exists()
        if not article or not article.active or not article.website_published:
            return {"roots": [], "children": [], "active_path": []}
        chain = _ancestor_chain(article)
        roots = [chain[0]] if chain else list(article._get_accessible_root_ancestors())
        children_rows = []
        for root in roots:
            for child in _published_children_of(root.id):
                children_rows.append(_serialize_tree_node(child, include_parent=True))
        return {
            "roots": [_serialize_tree_node(r, include_parent=True) for r in roots],
            "children": children_rows,
            "active_path": [node.id for node in chain],
        }

    @route("/knowledge/public/search", type="jsonrpc", auth="public", website=True)
    def knowledge_public_search(self, subsite_root_id, search_value=""):
        root = request.env["knowledge.article"].sudo().browse(int(subsite_root_id)).exists()
        if not root or not root.active or not root.website_published:
            return []
        allowed_ids = set(
            request.env["knowledge.article"]
            .sudo()
            .search(
                [
                    ("id", "child_of", root.id),
                    ("active", "=", True),
                    ("is_template", "=", False),
                    ("is_article_item", "=", False),
                    ("website_published", "=", True),
                ]
            )
            .ids
        )
        if not allowed_ids:
            return []
        raw_hits = (
            request.env["knowledge.article"]
            .sudo()
            .get_sorted_articles(search_query=(search_value or "").strip(), limit=30)
        )
        cleaned = []
        query_lower = (search_value or "").strip().lower()
        seen_ids = set()
        for row in raw_hits:
            aid = row.get("id")
            if aid not in allowed_ids or aid in seen_ids:
                continue
            seen_ids.add(aid)
            sanitized = {k: v for k, v in row.items() if k not in STRIPPED_SEARCH_KEYS}
            sanitized["url"] = f"/knowledge/article/{aid}"
            cleaned.append(sanitized)
        if query_lower and not cleaned:
            fallback = (
                request.env["knowledge.article"]
                .sudo()
                .search(
                    [
                        ("id", "in", list(allowed_ids)),
                        "|",
                        ("name", "ilike", query_lower),
                        ("body", "ilike", query_lower),
                    ],
                    limit=30,
                )
            )
            for rec in fallback:
                cleaned.append(
                    {
                        "id": rec.id,
                        "name": rec.name or _("Untitled"),
                        "display_name": rec.display_name,
                        "icon": rec.icon or "",
                        "url": f"/knowledge/article/{rec.id}",
                        "headline": "",
                    }
                )
        return cleaned


class KnowledgePortalWebsite(KnowledgePortal):
    def _prepare_knowledge_article_domain(self):
        domain = super()._prepare_knowledge_article_domain()
        partner_id = request.env.user.partner_id.id
        member_articles = (
            request.env["knowledge.article.member"]
            .sudo()
            .search([("partner_id", "=", partner_id), ("permission", "!=", "none")])
            .mapped("article_id")
            .ids
        )
        if request.env.user.share:
            if not member_articles:
                return [(0, "=", 1)]
            return domain + [
                ("id", "child_of", member_articles),
                ("user_has_access", "=", True),
            ]
        if not member_articles:
            return domain + [("internal_permission", "!=", "none")]
        return domain + [
            "|",
            ("internal_permission", "!=", "none"),
            ("id", "child_of", member_articles),
        ]
