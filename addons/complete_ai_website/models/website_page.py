# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Backend "Fill SEO with AI" action for website pages and SEO-capable records."""

from __future__ import annotations

from odoo import _, models


class WebsiteSeoMetadataAi(models.AbstractModel):
    _inherit = "website.seo.metadata"

    def action_complete_ai_fill_seo(self):
        """Generate and apply SEO meta title/description/keywords from page content."""
        self.ensure_one()
        helper = self.env["complete.ai.website.seo"]
        values = helper.generate_seo(self._name, self.id)
        helper.apply_seo(self._name, self.id, values)
        message = _(
            "AI SEO applied: title, description and %(count)s keywords.",
            count=len(values.get("keywords") or []),
        )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Fill SEO with AI"),
                "message": message,
                "type": "success",
                "sticky": False,
                "next": {"type": "ir.actions.act_window_close"},
            },
        }


class WebsitePageAi(models.Model):
    _inherit = "website.page"

    def action_complete_ai_fill_seo(self):
        """website.page delegates the SEO record data to its view record (CE behavior)."""
        self.ensure_one()
        return self.view_id.action_complete_ai_fill_seo()
