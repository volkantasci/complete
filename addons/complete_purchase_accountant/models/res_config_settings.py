# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Purchase accrual accounts in Settings.

The two accrual accounts already live on `res.company` in CE `purchase`
(`account_bills_to_receive_id`, `account_billed_not_received_id`); this module
only exposes them in the Invoicing settings block, per company, as CE does.
"""

from __future__ import annotations

from odoo import fields, models

ACCOUNT_DOMAIN = (
    "[('account_type', 'not in', ('off_balance', 'asset_receivable', 'liability_payable'))]"
)


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    account_bills_to_receive_id = fields.Many2one(
        related="company_id.account_bills_to_receive_id",
        readonly=False,
        domain=ACCOUNT_DOMAIN,
        check_company=True,
        help="Account holding the accrued value of goods received but not billed yet.",
    )
    account_billed_not_received_id = fields.Many2one(
        related="company_id.account_billed_not_received_id",
        readonly=False,
        domain=ACCOUNT_DOMAIN,
        check_company=True,
        help="Account holding the accrued value of goods billed but not received yet.",
    )
