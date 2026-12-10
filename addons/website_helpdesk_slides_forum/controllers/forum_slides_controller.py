# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.addons.website_helpdesk_forum.controllers.main import (
    WebsiteForumHelpdesk as BaseForumHelpdesk,
)

SUPPRESS_COURSES_KEY = "hide_forum_slides_link"


class ForumDirectorySlidesSuppressor(BaseForumHelpdesk):
    """Flag multi-forum Helpdesk views so redundant course catalog buttons stay hidden."""

    def _get_helpdesk_forums_render_values(self, team, forums) -> dict:
        context_payload = super()._get_helpdesk_forums_render_values(team, forums)
        context_payload[SUPPRESS_COURSES_KEY] = True
        return context_payload
