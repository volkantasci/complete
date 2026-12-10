# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from . import models, report


def _create_livechat_channel(env):
    """Ensure every Live Chat-enabled Helpdesk team owns a corresponding channel and sync group."""
    teams = env["helpdesk.team"].sudo().search([("use_website_helpdesk_livechat", "=", True)])
    if teams:
        teams._create_livechat_channel()
    env["helpdesk.team"].sudo()._check_website_helpdesk_livechat_group()
