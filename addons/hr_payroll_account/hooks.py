# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Pre-install cleanup for Payroll Accounting."""


def _salaries_account_journal_pre_init(
    env,
):
    """Free the SLR code for the payroll salary journal templates.

    When a journal already owns SLR in a company, move it to the first
    unused SLR<n> code of that company before the chart templates run.
    """
    journal_model = env["account.journal"].with_context(active_test=False)
    taken = journal_model.search([("code", "=", "SLR")])
    for journal in taken:
        company = journal.company_id
        index = 0
        while True:
            candidate = f"SLR{index}"
            conflict = journal_model.search_count(
                [
                    ("code", "=", candidate),
                    ("company_id", "=", company.id),
                    ("id", "!=", journal.id),
                ]
            )
            if not conflict:
                break
            index += 1
        journal.code = candidate
