# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Post-removal cleanup for the payroll SEPA bridge."""

SEPA_EXPORT_FORMATS = ("sepa", "iso20022_ch")


def _hr_payroll_account_iso20022_uninstall_hook(
    env,
):
    """Put any SEPA-format wizard rows back to the plain CSV choice."""
    try:
        wizard_env = env["hr.payroll.payment.report.wizard"]
    except KeyError:
        return
    leftovers = wizard_env.with_context(active_test=False).search(
        [("export_format", "in", list(SEPA_EXPORT_FORMATS))]
    )
    if leftovers:
        leftovers.write({"export_format": "csv"})
