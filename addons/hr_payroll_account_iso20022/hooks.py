# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Lifecycle hooks for the SEPA payroll payments bridge."""

from odoo import SUPERUSER_ID, api

SEPA_EXPORT_FORMATS = ("sepa", "iso20022_ch")


def _hr_payroll_account_iso20022_uninstall_hook(cr, registry):
    """Reset SEPA export formats back to CSV on module removal."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    try:
        wizard_env = env["hr.payroll.payment.report.wizard"]
    except KeyError:
        return
    wizards = wizard_env.with_context(active_test=False).search(
        [("export_format", "in", SEPA_EXPORT_FORMATS)]
    )
    for wizard in wizards:
        wizard.export_format = "csv"
