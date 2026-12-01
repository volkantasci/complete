# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError
from odoo.tools import hmac as odoo_hmac

PERMISSION_VALUES = [
    ("write", "Can edit"),
    ("read", "Can read"),
    ("none", "No access"),
]


class KnowledgeArticleMember(models.Model):
    _name = "knowledge.article.member"
    _description = "Article Member"
    _rec_name = "partner_id"

    article_id = fields.Many2one(
        comodel_name="knowledge.article",
        string="Article",
        required=True,
        index=True,
        ondelete="cascade",
    )
    article_member_avatar = fields.Image(
        string="Avatar",
        related="partner_id.avatar_128",
        readonly=True,
    )
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Partner",
        required=True,
        index=True,
        ondelete="cascade",
    )
    permission = fields.Selection(
        selection=PERMISSION_VALUES,
        string="Permission",
        required=True,
        default="read",
    )
    article_permission = fields.Selection(
        string="Article Permission",
        related="article_id.inherited_permission",
        store=True,
        readonly=True,
    )

    _unique_article_partner = models.Constraint(
        "UNIQUE(article_id, partner_id)",
        "A partner can only hold one explicit membership entry per article.",
    )

    @api.constrains("permission", "article_permission")
    def _check_is_writable(self):
        if self.env.context.get("knowledge_skip_writer_check"):
            return
        articles = self.mapped("article_id").filtered(lambda a: a.active)
        if articles:
            articles._check_is_writable()

    def write(self, vals):
        if not self.env.su and not self.env.user.has_group("base.group_system"):
            if "article_id" in vals or "partner_id" in vals:
                raise AccessError(
                    _(
                        "Only system administrators may reassign a membership record "
                        "to a different article or partner."
                    )
                )
        res = super().write(vals)
        if "permission" in vals and not self.env.context.get("knowledge_skip_category_sync"):
            self.mapped("article_id").sudo()._recompute_tree_categories()
        return res

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        if not self.env.context.get("knowledge_skip_category_sync"):
            records.mapped("article_id").sudo()._recompute_tree_categories()
        return records

    @api.ondelete(at_uninstall=False)
    def _unlink_except_no_writer(self):
        if self.env.context.get("knowledge_skip_writer_check"):
            return
        affected = self.mapped("article_id").filtered(lambda a: a.active and not a.is_template)
        removed_pairs = {(m.article_id.id, m.partner_id.id) for m in self}
        for article in affected:
            if article.inherited_permission == "write":
                continue
            effective = article.sudo()._get_effective_members_map()
            remaining_writers = [
                pid
                for pid, info in effective.items()
                if info["permission"] == "write"
                and (info["origin_article_id"], pid) not in removed_pairs
            ]
            if not remaining_writers:
                raise ValidationError(
                    _(
                        "At least one editor must remain on '%s'. "
                        "Assign another editor before removing this member.",
                        article.display_name,
                    )
                )

    def unlink(self):
        articles = self.mapped("article_id")
        res = super().unlink()
        if articles and not self.env.context.get("knowledge_skip_category_sync"):
            articles.exists().sudo()._recompute_tree_categories()
        return res

    def _get_invitation_hash(self):
        self.ensure_one()
        payload = (
            self.id,
            self.create_date.isoformat() if self.create_date else "",
            self.partner_id.id,
            self.article_id.id,
        )
        return odoo_hmac(self.env(su=True), "knowledge-article-invite", payload)
