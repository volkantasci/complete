# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import api, fields, models

from ..models.knowledge_article_member import PERMISSION_VALUES


class KnowledgeInvite(models.TransientModel):
    _name = "knowledge.invite"
    _description = "Knowledge Invite Wizard"

    article_id = fields.Many2one(
        comodel_name="knowledge.article",
        string="Article",
        required=True,
        ondelete="cascade",
        default=lambda self: self.env.context.get("active_id"),
    )
    have_share_partners = fields.Boolean(
        string="Has External Partners",
        compute="_compute_have_share_partners",
    )
    partner_ids = fields.Many2many(
        comodel_name="res.partner",
        string="Recipients",
        required=True,
    )
    permission = fields.Selection(
        selection=PERMISSION_VALUES,
        string="Permission",
        required=True,
        default="write",
    )
    message = fields.Html(string="Extra Comment")

    @api.depends("partner_ids", "partner_ids.partner_share")
    def _compute_have_share_partners(self):
        for wizard in self:
            wizard.have_share_partners = any(p.partner_share for p in wizard.partner_ids)

    def action_invite_members(self):
        self.ensure_one()
        self.article_id.invite_members(
            self.partner_ids,
            self.permission,
            message=self.message,
        )
        return {"type": "ir.actions.act_window_close"}
