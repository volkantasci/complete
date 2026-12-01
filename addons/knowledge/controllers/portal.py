# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo.addons.portal.controllers.portal import CustomerPortal
from odoo.http import request


class KnowledgePortal(CustomerPortal):
    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        if "knowledge_count" in counters:
            values["knowledge_count"] = request.env["knowledge.article"].search_count(
                [
                    ("active", "=", True),
                    ("is_template", "=", False),
                    ("is_article_item", "=", False),
                ]
            )
        return values
