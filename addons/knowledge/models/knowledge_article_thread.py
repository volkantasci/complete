# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import hmac as odoo_hmac
from odoo.tools import html2plaintext


class KnowledgeArticleThread(models.Model):
    _name = "knowledge.article.thread"
    _description = "Article Discussion Thread"
    _inherit = ["mail.thread"]
    _mail_post_access = "read"
    _order = "write_date desc, id desc"

    article_anchor_text = fields.Text(string="Anchor Text")
    article_id = fields.Many2one(
        comodel_name="knowledge.article",
        string="Article",
        required=True,
        readonly=True,
        index=True,
        ondelete="cascade",
    )
    is_resolved = fields.Boolean(
        string="Thread Closed",
        default=False,
        tracking=True,
    )

    @staticmethod
    def _clean_anchor_text(raw_text):
        if not raw_text:
            return False
        plain = html2plaintext(str(raw_text)).strip()
        if len(plain) > 1200:
            plain = plain[:1200].rstrip() + "..."
        return plain

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if "article_anchor_text" in vals:
                vals["article_anchor_text"] = self._clean_anchor_text(vals["article_anchor_text"])
        return super().create(vals_list)

    def write(self, vals):
        if "is_resolved" in vals and len(self) > 1:
            raise ValidationError(
                _("Discussion threads must be resolved or reopened one at a time.")
            )
        if "article_anchor_text" in vals:
            vals = dict(
                vals, article_anchor_text=self._clean_anchor_text(vals["article_anchor_text"])
            )
        return super().write(vals)

    def _get_resolve_token(self):
        self.ensure_one()
        return odoo_hmac(
            self.env(su=True), "knowledge-thread-resolve", (self.id, self.article_id.id)
        )

    def _creation_message(self):
        return False

    def message_post(self, **kwargs):
        self.ensure_one()
        post_kwargs = dict(kwargs)
        if self.env.user.share:
            allowed_keys = {"body", "partner_ids", "author_id", "attachment_ids"}
            post_kwargs = {k: v for k, v in post_kwargs.items() if k in allowed_keys}
            post_kwargs["author_id"] = self.env.user.partner_id.id
        post_kwargs["message_type"] = "comment"
        post_kwargs["subtype_xmlid"] = "mail.mt_comment"
        post_kwargs["email_layout_xmlid"] = "knowledge.knowledge_mail_notification_layout"
        return super().message_post(**post_kwargs)

    def _notify_get_recipients(self, message, **kwargs):
        recipients = super()._notify_get_recipients(message, **kwargs)
        mentioned_ids = set(message.partner_ids.ids) if message else set()
        return [r for r in recipients if r.get("id") in mentioned_ids]

    def _get_access_action(self, access_uid=None, force_website=False):
        self.ensure_one()
        return {
            "type": "ir.actions.act_url",
            "url": f"/knowledge/article/{self.article_id.id}",
            "target": "self",
        }
