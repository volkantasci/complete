# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import models


class ResPartner(models.Model):
    _inherit = "res.partner"

    def unlink(self):
        private_articles = (
            self.env["knowledge.article"]
            .sudo()
            .with_context(active_test=False)
            .search(
                [
                    ("category", "=", "private"),
                    ("article_member_ids.partner_id", "in", self.ids),
                ]
            )
        )
        if private_articles:
            private_articles.with_context(knowledge_skip_writer_check=True).unlink()
        return super().unlink()
