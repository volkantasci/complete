# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import api, models


class ResUsers(models.Model):
    _inherit = "res.users"

    @api.model_create_multi
    def create(self, vals_list):
        users = super().create(vals_list)
        if not self.env.context.get("knowledge_skip_onboarding_article"):
            internal_users = users.filtered(lambda u: not u.share and u.active)
            if internal_users:
                internal_users._generate_tutorial_articles()
        return users

    def _generate_tutorial_articles(self):
        Article = self.env["knowledge.article"].sudo()
        Favorite = self.env["knowledge.article.favorite"].sudo()
        template = self.env.ref(
            "knowledge.knowledge_article_user_onboarding",
            raise_if_not_found=False,
        )
        for user in self.filtered(lambda u: not u.share and u.active):
            existing = Article.search(
                [
                    ("category", "=", "private"),
                    ("is_template", "=", False),
                    ("article_member_ids.partner_id", "=", user.partner_id.id),
                ],
                limit=1,
            )
            if existing:
                continue
            title = f"Welcome {user.name}"
            if template:
                body = self.env["ir.qweb"]._render(
                    "knowledge.knowledge_article_user_onboarding",
                    {"user": user, "article_title": title},
                )
            else:
                body = (
                    f"<h1>{title}</h1>"
                    "<p>Start organizing notes, guides, and team references here.</p>"
                )
            article = Article.with_context(
                knowledge_skip_writer_check=True,
                tracking_disable=True,
                mail_create_nosubscribe=True,
            ).create(
                {
                    "name": title,
                    "icon": "\U0001f44b",
                    "body": body,
                    "internal_permission": "none",
                    "is_article_visible_by_everyone": False,
                    "article_member_ids": [
                        (0, 0, {"partner_id": user.partner_id.id, "permission": "write"})
                    ],
                }
            )
            Favorite.create(
                {
                    "article_id": article.id,
                    "user_id": user.id,
                }
            )
