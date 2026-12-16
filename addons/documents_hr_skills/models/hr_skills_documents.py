# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64

from odoo import api, fields, models

_CERT_FOLDER_LABEL = "Certificate"


def _archive_certificate_binary(records, label_getter) -> None:
    """Copy uploaded certificate binary fields into each employee's Certificate subfolder."""
    Attachment = records.env["ir.attachment"].sudo().with_context(no_document=True)
    Document = (
        records.env["documents.document"]
        .sudo()
        .with_context(no_document=True, documents_skip_audit=True)
    )
    for rec in records.sudo():
        payload = rec.certificate_file
        emp = rec.employee_id
        if not payload or not emp:
            continue
        if not emp.hr_employee_certificate_folder_id:
            emp._generate_employee_certificate_folder()
        cert_folder = emp.hr_employee_certificate_folder_id
        if not cert_folder:
            continue
        raw_bytes = base64.b64decode(payload) if isinstance(payload, str) else bytes(payload)
        is_pdf = raw_bytes.startswith(b"%PDF-")
        title = (label_getter(rec) or "certificate").strip()
        filename = f"{title}.pdf" if is_pdf and not title.lower().endswith(".pdf") else title
        mimetype = "application/pdf" if is_pdf else "application/octet-stream"
        att = Attachment.create(
            {
                "name": filename,
                "type": "binary",
                "raw": raw_bytes,
                "mimetype": mimetype,
                "res_model": rec._name,
                "res_id": rec.id,
            }
        )
        Document.create(
            {
                "name": filename,
                "type": "binary",
                "attachment_id": att.id,
                "folder_id": cert_folder.id,
                "res_model": rec._name,
                "res_id": rec.id,
                "partner_id": emp.work_contact_id.id or False,
                "company_id": (emp.company_id or records.env.company).id,
                "access_internal": "none",
                "access_via_link": "none",
                "is_access_via_link_hidden": True,
                "owner_id": False,
            }
        )


class HubHrEmployeeSkills(models.Model):
    _inherit = "hr.employee"

    hr_employee_certificate_folder_id = fields.Many2one(
        comodel_name="documents.document",
        string="Certificates Subfolder",
        copy=False,
        groups="base.group_system,hr.group_hr_user",
        domain="[('type', '=', 'folder'), ('shortcut_document_id', '=', False)]",
    )

    def _get_reserved_employee_subfolders(self) -> set[str]:
        reserved = set(super()._get_reserved_employee_subfolders())
        reserved.add(_CERT_FOLDER_LABEL)
        return reserved

    def _generate_employee_certificate_folder(self) -> None:
        Doc = (
            self.env["documents.document"]
            .sudo()
            .with_context(documents_skip_audit=True, no_document=True)
        )
        Access = self.env["documents.access"].sudo()
        for emp in self.sudo():
            if not emp.hr_employee_folder_id:
                emp._generate_employee_documents_folders()
            root = emp.hr_employee_folder_id
            if not root:
                continue
            existing = emp.hr_employee_certificate_folder_id
            if existing and existing.exists() and existing.active:
                continue
            found = Doc.with_context(active_test=False).search(
                [
                    ("folder_id", "=", root.id),
                    ("type", "=", "folder"),
                    ("name", "=", _CERT_FOLDER_LABEL),
                ],
                limit=1,
            )
            company = emp.company_id or self.env.company
            if not found:
                found = Doc.create(
                    {
                        "name": _CERT_FOLDER_LABEL,
                        "type": "folder",
                        "folder_id": root.id,
                        "sequence": 90,
                        "access_internal": "none",
                        "access_via_link": "none",
                        "is_access_via_link_hidden": True,
                        "company_id": company.id,
                        "owner_id": False,
                    }
                )
            elif not found.active:
                found.write({"active": True})
            hr_group = company.documents_hr_group_id
            if hr_group and not found.access_ids.filtered(
                lambda a, gid=hr_group.id: a.group_id.id == gid
            ):
                Access.create({"document_id": found.id, "group_id": hr_group.id, "role": "edit"})
            emp.with_context(skip_emp_folder_rename=True).write(
                {"hr_employee_certificate_folder_id": found.id}
            )

    def _generate_employee_documents_folders(self, skip_subfolders: bool = False) -> None:
        super()._generate_employee_documents_folders(skip_subfolders=skip_subfolders)
        self._generate_employee_certificate_folder()


class HubHrEmployeeSkillCert(models.Model):
    _inherit = "hr.employee.skill"

    def save_certificates(self) -> None:
        _archive_certificate_binary(self, lambda r: r.skill_id.name or r.display_name)

    @api.model_create_multi
    def create(self, vals_list):
        created = super().create(vals_list)
        with_cert = created.filtered("certificate_file")
        if with_cert:
            with_cert.save_certificates()
        return created

    def write(self, vals):
        outcome = super().write(vals)
        if vals.get("certificate_file"):
            self.filtered("certificate_file").save_certificates()
        return outcome


class HubHrResumeLineCert(models.Model):
    _inherit = "hr.resume.line"

    def save_certificates(self) -> None:
        _archive_certificate_binary(self, lambda r: r.name or r.display_name)

    @api.model_create_multi
    def create(self, vals_list):
        created = super().create(vals_list)
        with_cert = created.filtered("certificate_file")
        if with_cert:
            with_cert.save_certificates()
        return created

    def write(self, vals):
        outcome = super().write(vals)
        if vals.get("certificate_file"):
            self.filtered("certificate_file").save_certificates()
        return outcome
