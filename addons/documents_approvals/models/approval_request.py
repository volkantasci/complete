# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields as of
from odoo import models


class HubApprovalRequest(models.Model):
    _name = "approval.request"
    _inherit = ["approval.request", "documents.mixin"]

    documents_enabled = of.Boolean(
        related="company_id.documents_approvals_settings",
        string="Documents Sync Enabled",
    )

    def _check_create_documents(self) -> bool:
        self.ensure_one()
        company = self.company_id or self.env.company
        return bool(company.documents_approvals_settings and company.approvals_folder_id)

    def _get_document_folder(self) -> object:
        company = self.company_id or self.env.company
        return company.approvals_folder_id

    def _get_document_tags(self):
        company = self.company_id or self.env.company
        return company.approvals_tag_ids

    def _get_document_owner(self) -> object:
        return self.env.user

    def _get_document_partner(self) -> object:
        return self.request_owner_id.partner_id

    def _get_document_vals_access_rights(self) -> dict:
        return {
            "access_internal": "none",
            "access_via_link": "view",
            "is_access_via_link_hidden": False,
        }

    def _get_document_members(self) -> dict:
        owner_partner = self.request_owner_id.partner_id
        return {owner_partner.id: "view"} if owner_partner else {}

    def action_get_attachment_view(self) -> dict:
        self.ensure_one()
        if (self.company_id or self.env.company).documents_approvals_settings:
            action_dict = self.action_open_documents()
            return action_dict
        fallback = super().action_get_attachment_view()
        return fallback
