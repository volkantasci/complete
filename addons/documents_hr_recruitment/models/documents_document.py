# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models
from odoo.exceptions import UserError

_DOC_MODEL = "documents.document"


class HubRecruitmentDocument(models.Model):
    _inherit = _DOC_MODEL

    def document_hr_recruitment_create_hr_applicant(self) -> dict:
        if any(rec.type != "binary" or rec.shortcut_document_id for rec in self):
            raise UserError(
                self.env._("Applicants can only be created from standard binary file documents.")
            )
        Applicant = self.env["hr.applicant"]
        created = Applicant
        for doc in self:
            candidate_name = (doc.name or self.env._("New Applicant")).rsplit(".", 1)[0]
            app_vals = {"partner_name": candidate_name}
            if "candidate_id" in Applicant._fields:
                cand = self.env["hr.candidate"].create({"partner_name": candidate_name})
                app_vals["candidate_id"] = cand.id
            if doc.partner_id:
                app_vals["partner_id"] = doc.partner_id.id
            applicant = Applicant.with_context(no_document=True).create(app_vals)
            att = doc.attachment_id
            if att:
                has_external_link = bool(
                    (att.res_model and att.res_model != _DOC_MODEL)
                    or (doc.res_model and doc.res_id)
                )
                if has_external_link:
                    dup = (
                        att.sudo()
                        .with_context(no_document=True)
                        .copy({"res_model": "hr.applicant", "res_id": applicant.id})
                    )
                    self.sudo().with_context(no_document=True).create(
                        {
                            "name": dup.name,
                            "type": "binary",
                            "attachment_id": dup.id,
                            "folder_id": doc.folder_id.id,
                            "res_model": "hr.applicant",
                            "res_id": applicant.id,
                            "company_id": applicant.company_id.id or self.env.company.id,
                            "tag_ids": [(6, 0, doc.tag_ids.ids)],
                        }
                    )
                else:
                    att.sudo().with_context(no_document=True).write(
                        {"res_model": "hr.applicant", "res_id": applicant.id}
                    )
                    doc.with_context(no_document=True).write(
                        {"res_model": "hr.applicant", "res_id": applicant.id}
                    )
            created |= applicant
        action = {
            "type": "ir.actions.act_window",
            "name": self.env._("Applicants"),
            "res_model": "hr.applicant",
            "domain": [("id", "in", created.ids)],
            "context": dict(self.env.context),
        }
        if len(created) == 1:
            action.update({"view_mode": "form", "views": [(False, "form")], "res_id": created.id})
        else:
            action.update(
                {
                    "view_mode": "kanban,list,form",
                    "views": [(False, "kanban"), (False, "list"), (False, "form")],
                }
            )
        return action
