# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only


def _create_helpdesk_team(env):
    """Provision a default Customer Care team for every company lacking one."""
    default_team = env.ref("helpdesk.helpdesk_team1", raise_if_not_found=False)
    excluded_company = default_team.company_id if default_team else env["res.company"]
    companies = env["res.company"].search([("id", "!=", excluded_company.id)])
    if companies:
        companies._create_helpdesk_team()
