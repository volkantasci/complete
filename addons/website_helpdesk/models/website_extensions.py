# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class WebsiteHelpdeskIntegration(models.Model):
    _inherit = "website"

    def get_suggested_controllers(self):
        items = super().get_suggested_controllers()
        items.append(
            (self.env._("Customer Support Satisfaction"), "/helpdesk/rating", "website_helpdesk")
        )
        return items

    def configurator_get_footer_links(self):
        links = super().configurator_get_footer_links()
        links.append({"text": self.env._("Help"), "href": "/help"})
        return links

    def _search_get_details(self, search_type, order, options):
        if search_type == "knowledge_and_forum":
            parts = []
            parts.extend(super()._search_get_details("knowledge", order, options))
            parts.extend(super()._search_get_details("forums", order, options))
            return parts
        return super()._search_get_details(search_type, order, options)


class WebsiteMenuHelpdesk(models.Model):
    _inherit = "website.menu"

    def _compute_visible(self):
        super()._compute_visible()
        helpdesk_menus = self.filtered(lambda m: (m.url or "").rstrip("/") == "/helpdesk")
        if not helpdesk_menus:
            return
        is_internal = self.env.user._is_internal()
        team_env = self.env["helpdesk.team"].sudo()
        for menu in helpdesk_menus:
            teams = team_env.search(
                [("website_menu_id", "=", menu.id), ("use_website_helpdesk_form", "=", True)]
            )
            if not teams:
                continue
            menu.is_visible = True if is_internal else any(teams.mapped("is_published"))


class WebsitePageHelpdesk(models.Model):
    _inherit = "website.page"

    def _allow_to_use_cache(self, request):
        if (self.url or "").rstrip("/") == "/your-ticket-has-been-submitted":
            return False
        return super()._allow_to_use_cache(request)
