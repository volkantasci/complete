# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""JSON-RPC endpoints for the "Fill with AI" SEO dialog button."""

from __future__ import annotations

from odoo import http
from odoo.exceptions import AccessError, UserError
from odoo.http import request


class CompleteAiWebsiteController(http.Controller):
    @http.route(
        ["/complete_ai_website/generate_seo"],
        type="jsonrpc",
        auth="user",
        methods=["POST"],
        website=True,
    )
    def generate_seo(self, res_model, res_id, lang=None):
        """Return AI-generated SEO title/description/keywords for a page record.

        The dialog posts the *current* in-page title/description (unsaved edits) as
        hint content; the authoritative page body is read from the record on the
        server. Only website editors or users with write access on the record may
        call this route.
        """
        if not res_model or not res_id:
            raise UserError(request.env._("Missing record reference for SEO generation."))
        try:
            return request.env["complete.ai.website.seo"].generate_seo(
                res_model, res_id, lang=lang
            )
        except AccessError as exc:
            raise AccessError(request.env._("You cannot generate SEO for this page.")) from exc

    @http.route(
        ["/complete_ai_website/apply_seo"],
        type="jsonrpc",
        auth="user",
        methods=["POST"],
        website=True,
    )
    def apply_seo(self, res_model, res_id, values):
        if not res_model or not res_id or not isinstance(values, dict):
            raise UserError(request.env._("Missing SEO values to apply."))
        return request.env["complete.ai.website.seo"].apply_seo(
            res_model, res_id, values
        )
