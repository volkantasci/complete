# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo.addons.portal.controllers.portal import CustomerPortal
from odoo.http import request


class KnowledgePortal(CustomerPortal):
    def _prepare_portal_counter_values(self, counter):
        if counter == "knowledge_count":
            return "knowledge.article", self._prepare_knowledge_article_domain(), "read"
        return super()._prepare_portal_counter_values(counter)

    def _prepare_knowledge_article_domain(self):
        return [
            ("active", "=", True),
            ("is_template", "=", False),
            ("is_article_item", "=", False),
        ]

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        if "knowledge_count" in counters:
            values["knowledge_count"] = request.env["knowledge.article"].search_count(
                self._prepare_knowledge_article_domain()
            )
        return values
