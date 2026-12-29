# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Manufacturing WIP and inventory valuation settings bridge.

The Manufacturing WIP account fields already live on `res.company` in CE
`stock_account` and the WIP wizard in CE `mrp_account`; this module only
exposes both in Settings and adds the valued-location shortcut. No model is
changed.
"""

from __future__ import annotations

from odoo import fields, models

ACCOUNT_DOMAIN = (
    "[('account_type', 'not in', ('off_balance', 'asset_receivable', 'liability_payable'))]"
)


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    account_production_wip_account_id = fields.Many2one(
        related="company_id.account_production_wip_account_id",
        readonly=False,
        domain=ACCOUNT_DOMAIN,
        help=(
            "Debited when a Manufacturing WIP entry is posted; existing CE "
            "stock account fields are exposed here and stay per company."
        ),
    )
    account_production_wip_overhead_account_id = fields.Many2one(
        related="company_id.account_production_wip_overhead_account_id",
        readonly=False,
        domain=ACCOUNT_DOMAIN,
        help="Credited for the work-center overhead of a Manufacturing WIP entry.",
    )

    def action_stock_open_valued_locations(self):
        """Open the valued stock locations list with the CE Production and Inventory
        Loss filters pre-applied (the two location usages that carry a valuation
        account and appear in stock valuation reclassification)."""
        return self.env["ir.actions.actions"]._for_xml_id(
            "complete_mrp_accountant.action_prod_inv_location_form"
        )

    def action_open_inventory_valuation_categories(self):
        """Open the product categories where CE chooses Valuation, Cost Method and
        Stock Valuation Account per category (no EE company-level valuation fields)."""
        return self.env["ir.actions.actions"]._for_xml_id(
            "product.product_category_action_form"
        )
