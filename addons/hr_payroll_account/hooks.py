# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Lifecycle hooks for the Payroll Accounting bridge."""

from odoo import SUPERUSER_ID, api


def _salaries_account_journal_pre_init(cr, registry):
    """Free the SLR journal code before chart-template setup.

    Any pre-existing journal already using the SLR code is renamed to the
    next free SLR<n> code of its company so the payroll chart templates can
    create their SLR salary journal without a clash.
    """
    env = api.Environment(cr, SUPERUSER_ID, {})
    journal_env = env["account.journal"].with_context(active_test=False)
    slr_journals = journal_env.search([("code", "=", "SLR")])
    for journal in slr_journals:
        company = journal.company_id
        suffix = 0
        while True:
            code = f"SLR{suffix}"
            clash = journal_env.search_count(
                [
                    ("code", "=", code),
                    ("company_id", "=", company.id),
                    ("id", "!=", journal.id),
                ]
            )
            if not clash:
                break
            suffix += 1
        journal.code = code
