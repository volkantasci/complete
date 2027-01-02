# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""API keys accepted by the MCP endpoint."""

from __future__ import annotations

import hashlib
import secrets

from odoo import api, fields, models


class CompleteAiMcpToken(models.Model):
    _name = "complete.ai.mcp.token"
    _description = "MCP API Key"
    _order = "id desc"

    name = fields.Char(required=True, string="Label")
    token_digest = fields.Char(
        string="Key Digest",
        readonly=True,
        copy=False,
        help="SHA-256 digest of the API key; the plain key is only shown once at creation.",
    )
    token_hint = fields.Char(string="Key Hint", readonly=True, copy=False)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
        help="Records read or written with this key are limited to this company when set.",
    )
    user_id = fields.Many2one(
        "res.users",
        string="Run As User",
        default=lambda self: self.env.user,
        help="Record access rules of this user are applied to every MCP tool call.",
    )
    allow_write = fields.Boolean(
        string="Allow Create / Update",
        default=False,
        help="When disabled this key can only list, search and read records.",
    )
    allowed_model_ids = fields.Many2many(
        "complete.ai.mcp.model",
        string="Allowed Models",
        help="Leave empty to use the global allow-list on the MCP configuration.",
    )
    rate_limit = fields.Integer(
        string="Requests per Minute",
        default=60,
        help="Maximum tool calls per minute for this key; 0 means the global setting.",
    )
    last_used = fields.Datetime(string="Last Used", readonly=True)
    request_count = fields.Integer(string="Requests", default=0, readonly=True)
    new_key = fields.Char(string="API Key", readonly=True, copy=False, store=False)

    @api.model
    def _hash_key(self, raw_key: str) -> str:
        return hashlib.sha256((raw_key or "").encode("utf-8")).hexdigest()

    def _generate_key(self) -> str:
        return "mcp_" + secrets.token_urlsafe(32)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("token_digest"):
                raw = vals.pop("new_key", None) or self._generate_key()
                vals["token_digest"] = self._hash_key(raw)
                vals["token_hint"] = raw[:8] + "..." + raw[-4:]
                vals["new_key"] = raw
        return super().create(vals_list)

    def action_regenerate_key(self):
        for token in self:
            raw = token._generate_key()
            token.write(
                {
                    "token_digest": token._hash_key(raw),
                    "token_hint": raw[:8] + "..." + raw[-4:],
                    "new_key": raw,
                }
            )
        return True

    @api.model
    def _lookup_by_key(self, raw_key: str):
        if not raw_key or not isinstance(raw_key, str):
            return self.browse()
        digest = self._hash_key(raw_key.strip())
        token = self.sudo().search([("token_digest", "=", digest), ("active", "=", True)], limit=1)
        return token
