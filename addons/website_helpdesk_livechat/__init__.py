# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from . import models, report

TEAM_MODEL = "helpdesk.team"


def _init_helpdesk_livechat_bridge(env):
    """Bootstrap live chat channels for opted-in support teams and refresh access group sync."""
    team_rs = env[TEAM_MODEL].sudo()
    opted_in = team_rs.search([("use_website_helpdesk_livechat", "=", True)])
    if opted_in:
        opted_in._create_livechat_channel()
    team_rs._check_website_helpdesk_livechat_group()
