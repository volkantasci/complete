# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo.addons.mail.controllers.discuss.messaging_menu import DiscussMessagingMenuController
from odoo.fields import Domain


class WhatsAppMessagingMenuController(DiscussMessagingMenuController):
    def _get_menu_tab_domain(self, tab_id):
        if tab_id != "whatsapp":
            return super()._get_menu_tab_domain(tab_id)
        pinned_ids = (
            self.env["discuss.channel.member"]
            .sudo()
            .search_fetch([("is_self", "=", True), ("is_pinned", "=", True)])
            .channel_id.ids
        )
        return Domain([("channel_type", "=", "whatsapp"), ("id", "in", pinned_ids)])

    def _get_menu_tab_filter_domain(self, tab_id, filter_id):
        if (tab_id, filter_id) == ("whatsapp", "whatsapp_unread"):
            return Domain("self_member_id.is_unread", "=", True)
        return super()._get_menu_tab_filter_domain(tab_id, filter_id)
