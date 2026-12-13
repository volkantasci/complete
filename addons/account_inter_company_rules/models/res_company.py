# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models

_DOCUMENT_STATES = [("draft", "Draft"), ("posted", "Validated")]


class CompleteInterCompanyCompany(models.Model):
    _inherit = "res.company"

    intercompany_generate_bills_refund = fields.Boolean(
        default=False,
        string="Generate Bills and Refunds",
    )
    intercompany_document_state = fields.Selection(
        selection=_DOCUMENT_STATES,
        default="draft",
        string="Create as",
    )
    intercompany_purchase_journal_id = fields.Many2one(
        comodel_name="account.journal",
        default=False,
        string="Purchase Journal",
        compute="_compute_intercompany_purchase_journal_id",
        store=True,
        readonly=False,
        domain="[('type', '=', 'purchase'), ('company_id', '=', id)]",
    )

    @api.depends("intercompany_purchase_journal_id")
    def _compute_intercompany_purchase_journal_id(self) -> None:
        missing = self.filtered(lambda co: not co.intercompany_purchase_journal_id)
        for company in missing:
            company.intercompany_purchase_journal_id = (
                self.env["account.journal"]
                .with_company(company)
                .search(
                    [("type", "=", "purchase"), ("company_id", "=", company.id)],
                    limit=1,
                )
            )

    @api.model
    def _find_company_from_partner(self, partner_id: int) -> models.Model:
        """Return the company whose partner is the given one or an ancestor of it.

        The lookup runs as superuser so that any company can be resolved from
        any partner, regardless of the current user's multi-company rights.
        """
        env_su = self.env(su=True)
        commercial_partner = env_su["res.partner"].browse(partner_id).commercial_partner_id
        if not commercial_partner:
            return env_su["res.company"].browse()
        partner_ids = env_su["res.partner"].search(
            [("id", "parent_of", commercial_partner.id)]
        ).ids
        if commercial_partner.id not in partner_ids:
            partner_ids.append(commercial_partner.id)
        return env_su["res.company"].search([("partner_id", "in", partner_ids)])
