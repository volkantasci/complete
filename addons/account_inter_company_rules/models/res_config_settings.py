# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class CompleteInterCompanySettings(models.TransientModel):
    _inherit = "res.config.settings"

    intercompany_generate_bills_refund = fields.Boolean(
        related="company_id.intercompany_generate_bills_refund",
        readonly=False,
        string="Generate Bills and Refunds",
    )
    intercompany_document_state = fields.Selection(
        related="company_id.intercompany_document_state",
        readonly=False,
        string="Create as",
    )
    intercompany_purchase_journal_id = fields.Many2one(
        comodel_name="account.journal",
        related="company_id.intercompany_purchase_journal_id",
        readonly=False,
        string="Purchase Journal",
        domain="[('type', '=', 'purchase'), ('company_id', '=', company_id)]",
    )
