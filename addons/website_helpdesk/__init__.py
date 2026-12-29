# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command

from . import controllers, models


def _configure_teams(env):
    """Enable Website Form on an initial portal team, or provision a default public team."""
    team_model = env["helpdesk.team"].sudo()
    portal_team = team_model.search(
        [
            ("active", "=", True),
            ("privacy_visibility", "=", "portal"),
            ("company_id", "=", env.company.id),
        ],
        order="sequence asc, name asc, id asc",
        limit=1,
    )
    if portal_team:
        portal_team.write({"use_website_helpdesk_form": True, "is_published": True})
    else:
        admin_user = env.ref("base.user_admin", raise_if_not_found=False)
        vals = {
            "name": env._("Customer Care (Public)"),
            "privacy_visibility": "portal",
            "use_sla": True,
            "use_website_helpdesk_form": True,
            "is_published": True,
        }
        if admin_user:
            vals["member_ids"] = [Command.link(admin_user.id)]
        team_model.create(vals)

    web_teams = team_model.search([("use_website_helpdesk_form", "=", True)])
    web_teams._ensure_submit_form_view()
    web_teams._ensure_website_menu()
