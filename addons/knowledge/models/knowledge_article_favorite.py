# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import _, api, fields, models
from odoo.exceptions import AccessError


class KnowledgeArticleFavorite(models.Model):
    _name = "knowledge.article.favorite"
    _description = "Favorite Article"
    _rec_name = "article_id"
    _order = "sequence asc, id desc"

    article_id = fields.Many2one(
        comodel_name="knowledge.article",
        string="Article",
        required=True,
        index=True,
        ondelete="cascade",
    )
    user_id = fields.Many2one(
        comodel_name="res.users",
        string="User",
        required=True,
        index=True,
        ondelete="cascade",
        default=lambda self: self.env.user,
    )
    is_article_active = fields.Boolean(
        string="Is Article Active",
        related="article_id.active",
        store=True,
        readonly=True,
    )
    sequence = fields.Integer(string="Sequence", default=0)

    _unique_article_user = models.Constraint(
        "UNIQUE(article_id, user_id)",
        "An article can only be favorited once per user.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        max_seq_by_user = {}
        for vals in vals_list:
            uid = vals.get("user_id") or self.env.uid
            if "sequence" not in vals or vals.get("sequence") in (None, False):
                if uid not in max_seq_by_user:
                    top = self.sudo().search(
                        [("user_id", "=", uid)],
                        order="sequence desc",
                        limit=1,
                    )
                    max_seq_by_user[uid] = top.sequence if top else 0
                max_seq_by_user[uid] += 1
                vals["sequence"] = max_seq_by_user[uid]
        records = super().create(vals_list)
        records.mapped("article_id").sudo()._recompute_favorite_count()
        return records

    def write(self, vals):
        if not self.env.su and not self.env.user.has_group("base.group_system"):
            if "article_id" in vals or "user_id" in vals:
                raise AccessError(
                    _(
                        "Only system administrators may reassign a favorite entry "
                        "to another user or article."
                    )
                )
        return super().write(vals)

    def unlink(self):
        articles = self.mapped("article_id")
        res = super().unlink()
        if articles:
            articles.exists().sudo()._recompute_favorite_count()
        return res

    @api.model
    def resequence_favorites(self, article_ids):
        """Apply an explicit top-to-bottom sequence order for the current user's favorites."""
        if not article_ids:
            return True
        existing = self.search(
            [
                ("user_id", "=", self.env.uid),
                ("article_id", "in", article_ids),
            ]
        )
        by_article = {fav.article_id.id: fav for fav in existing}
        seq = 1
        for art_id in article_ids:
            fav = by_article.get(art_id)
            if fav:
                fav.write({"sequence": seq})
                seq += 1
        return True
