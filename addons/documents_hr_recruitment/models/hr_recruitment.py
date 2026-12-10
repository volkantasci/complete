# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields as of
from odoo import models

_DOC_MODEL = "documents.document"


def _reviewer_partner_ids(applicant) -> set[int]:
    partners = set(applicant.sudo().interviewer_ids.mapped("partner_id").ids)
    recruiter = applicant.sudo().recruiter_id
    if recruiter:
        partner = recruiter.user_id.partner_id or recruiter.work_contact_id
        if partner:
            partners.add(partner.id)
    return partners


class HubHrJob(models.Model):
    _name = "hr.job"
    _inherit = ["hr.job", "documents.mixin"]

    documents_bridge_enabled = of.Boolean(
        related="company_id.documents_recruitment_settings",
        string="Documents Sync Enabled",
    )

    def _check_create_documents(self) -> bool:
        self.ensure_one()
        company = self.company_id or self.env.company
        return bool(company.documents_recruitment_settings and company.recruitment_folder_id)

    def _get_document_folder(self) -> object:
        company = self.company_id or self.env.company
        return company.recruitment_folder_id

    def _get_document_tags(self):
        company = self.company_id or self.env.company
        return company.recruitment_tag_ids

    def _get_documents_domain(self) -> list:
        self.ensure_one()
        applicant_ids = self.env["hr.applicant"].search([("job_id", "=", self.id)]).ids
        if not applicant_ids:
            return [
                ("type", "!=", "folder"),
                ("res_model", "=", "hr.job"),
                ("res_id", "=", self.id),
            ]
        return [
            ("type", "!=", "folder"),
            "|",
            "&",
            ("res_model", "=", "hr.job"),
            ("res_id", "=", self.id),
            "&",
            ("res_model", "=", "hr.applicant"),
            ("res_id", "in", applicant_ids),
        ]

    def _compute_document_count(self) -> None:
        Doc = self.env[_DOC_MODEL]
        for job in self:
            job.document_count = Doc.search_count(job._get_documents_domain())

    def action_open_attachments(self) -> dict:
        self.ensure_one()
        if (self.company_id or self.env.company).documents_recruitment_settings:
            action_dict = self.action_open_documents()
            return action_dict
        fallback = super().action_open_attachments()
        return fallback


class HubHrApplicant(models.Model):
    _name = "hr.applicant"
    _inherit = ["hr.applicant", "documents.mixin"]

    documents_bridge_enabled = of.Boolean(
        compute="_compute_documents_bridge_enabled",
        string="Documents Sync Enabled",
    )

    def _compute_documents_bridge_enabled(self) -> None:
        for app in self:
            if app.job_id:
                app.documents_bridge_enabled = bool(app.job_id.documents_bridge_enabled)
            else:
                company = app.company_id or self.env.company
                app.documents_bridge_enabled = bool(company.documents_recruitment_settings)

    def _check_create_documents(self) -> bool:
        self.ensure_one()
        company = self.company_id or self.job_id.company_id or self.env.company
        return bool(company.documents_recruitment_settings and company.recruitment_folder_id)

    def _get_document_folder(self) -> object:
        company = self.company_id or self.job_id.company_id or self.env.company
        return company.recruitment_folder_id

    def _get_document_tags(self):
        company = self.company_id or self.job_id.company_id or self.env.company
        return company.recruitment_tag_ids

    def _get_document_partner(self) -> object:
        return self.partner_id

    def _get_document_members(self) -> dict:
        return {pid: "view" for pid in _reviewer_partner_ids(self)}

    def write(self, vals):
        sync_acl = "interviewer_ids" in vals or "recruiter_id" in vals
        before_map = {app.id: _reviewer_partner_ids(app) for app in self} if sync_acl else {}
        outcome = super().write(vals)
        if not sync_acl:
            return outcome
        Doc = self.env[_DOC_MODEL].sudo()
        Access = self.env["documents.access"].sudo()
        for app in self:
            prev_pids = before_map.get(app.id, set())
            curr_pids = _reviewer_partner_ids(app)
            added = curr_pids - prev_pids
            removed = prev_pids - curr_pids
            if not (added or removed):
                continue
            docs = Doc.search(
                [
                    ("res_model", "=", "hr.applicant"),
                    ("res_id", "=", app.id),
                    ("type", "!=", "folder"),
                ]
            )
            for doc in docs:
                for pid in added:
                    if not doc.access_ids.filtered(lambda a, p=pid: a.partner_id.id == p):
                        Access.create({"document_id": doc.id, "partner_id": pid, "role": "view"})
                if removed:
                    stale = doc.access_ids.filtered(
                        lambda a, r=removed: a.partner_id.id in r and a.role == "view"
                    )
                    stale.unlink()
        return outcome

    def action_open_attachments(self) -> dict:
        self.ensure_one()
        company = self.company_id or self.job_id.company_id or self.env.company
        if company.documents_recruitment_settings:
            action_dict = self.action_open_documents()
            return action_dict
        fallback = super().action_open_attachments()
        return fallback
