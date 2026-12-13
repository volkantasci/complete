# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    intercompany_generate_bills_refund = fields.Boolean(
        string="Generate Bills and Refunds",
        related="company_id.intercompany_generate_bills_refund",
        readonly=False,
    )
    intercompany_document_state = fields.Selection(
        string="Create as",
        related="company_id.intercompany_document_state",
        readonly=False,
    )
    intercompany_purchase_journal_id = fields.Many2one(
        comodel_name="account.journal",
        string="Purchase Journal",
        related="company_id.intercompany_purchase_journal_id",
        readonly=False,
        domain="[('type', '=', 'purchase'), ('company_id', '=', company_id)]",
    )
