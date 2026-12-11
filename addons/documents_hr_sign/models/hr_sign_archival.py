# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from odoo import Command, api, fields, models
from odoo.addons.sign.models.sign_pdf_utils import as_raw_bytes
from odoo.exceptions import UserError

_DIRECT_SIGN_ACTION_REF = "documents_sign.ir_actions_server_create_sign_template_direct"
_SIGN_TAG_REF = "documents_hr_sign.document_tag_signature_request"
_HR_RESP_ROLE_REF = "hr_sign.sign_item_role_job_responsible"


def pin_direct_sign_action_on_companies(env, companies) -> None:
    server_action = env.ref(_DIRECT_SIGN_ACTION_REF, raise_if_not_found=False)
    if not server_action:
        return
    for company in companies.sudo():
        emp_root = company.documents_employee_folder_id
        if emp_root and emp_root.exists() and emp_root.active:
            emp_root._embed_action(server_action.id)


def _locate_hr_owner_target(sign_request):
    """Return (employee, res_model, res_id) when sign_request belongs to an employee or version."""
    req_su = sign_request.sudo()
    ref = req_su.reference_doc
    if ref and ref.exists():
        if ref._name == "hr.employee":
            return ref, "hr.employee", ref.id
        if ref._name == "hr.version" and ref.employee_id:
            return ref.employee_id, "hr.version", ref.id
        return None, False, False
    linked_ver = (
        req_su.env["hr.version"].sudo().search([("sign_request_ids", "in", [req_su.id])], limit=1)
    )
    if linked_ver and linked_ver.employee_id:
        return linked_ver.employee_id, "hr.version", linked_ver.id
    linked_emp = (
        req_su.env["hr.employee"].sudo().search([("sign_request_ids", "in", [req_su.id])], limit=1)
    )
    if linked_emp:
        return linked_emp, "hr.employee", linked_emp.id
    return None, False, False


def _choose_document_owner(sign_request, employee):
    if employee.user_id:
        return employee.user_id
    resp_role = sign_request.env.ref(_HR_RESP_ROLE_REF, raise_if_not_found=False)
    if resp_role:
        resp_item = sign_request.sudo().request_item_ids.filtered(
            lambda item, rid=resp_role.id: item.role_id.id == rid and item.partner_id.user_ids
        )[:1]
        if resp_item:
            return resp_item.partner_id.user_ids[:1]
    return sign_request.sudo().create_uid or False


def _ensure_active_employee_folder(employee):
    if not employee or not employee.active:
        return None
    if not employee.hr_employee_folder_id:
        employee.with_context()._generate_employee_documents_folders()
    folder = employee.hr_employee_folder_id
    return folder if (folder and folder.exists() and folder.active) else None


class ProtectedSignatureDocumentTag(models.Model):
    _inherit = "documents.tag"

    @api.ondelete(at_uninstall=False)
    def _unlink_except_contract_signature_tag(self) -> None:
        protected = self.env.ref(_SIGN_TAG_REF, raise_if_not_found=False)
        if protected and protected in self:
            raise UserError(
                self.env._(
                    "The 'Signature Request' tag is reserved for archived employee signature "
                    "documents and cannot be removed."
                )
            )


class CompanyEmployeeFolderSignAction(models.Model):
    _inherit = "res.company"

    def _generate_employee_documents_main_folders(self) -> object:
        result = super()._generate_employee_documents_main_folders()
        pin_direct_sign_action_on_companies(self.env, self)
        return result


class HrSignDocumentArchival(models.Model):
    _inherit = "sign.request"

    def _check_create_documents(self) -> bool:
        self.ensure_one()
        employee, _model, _rec_id = _locate_hr_owner_target(self)
        if _ensure_active_employee_folder(employee):
            return False
        return super()._check_create_documents()

    def _archive_completed_hr_documents(self, attachments=None) -> None:
        self.ensure_one()
        employee, target_model, target_id = _locate_hr_owner_target(self)
        folder = _ensure_active_employee_folder(employee)
        if not folder or not target_model or not target_id:
            return
        source_atts = (
            attachments
            if attachments is not None
            else self.sudo().completed_document_attachment_ids
        )
        if not source_atts:
            return
        env_su = self.env
        Doc = env_su["documents.document"].sudo().with_context(no_document=True)
        Att = env_su["ir.attachment"].sudo().with_context(no_document=True)
        sig_tag = env_su.ref(_SIGN_TAG_REF, raise_if_not_found=False)
        owner = _choose_document_owner(self, employee)
        company = employee.company_id or self.sudo().communication_company_id or env_su.company
        stamp = fields.Date.to_string(
            self.sudo().completion_date or fields.Date.context_today(self)
        )
        existing_docs = Doc.search(
            [
                ("folder_id", "=", folder.id),
                ("res_model", "=", target_model),
                ("res_id", "=", target_id),
                ("type", "!=", "folder"),
            ]
        )
        known_keys = {(d.name, d.attachment_id.checksum) for d in existing_docs if d.attachment_id}
        tag_cmds = [Command.set([sig_tag.id])] if sig_tag else []

        for att in source_atts.sudo():
            doc_label = f"{stamp} {employee.name}/{att.name or self.reference}"
            if (doc_label, att.checksum) in known_keys:
                continue
            cloned_att = Att.create(
                {
                    "name": att.name or f"{self.reference}.pdf",
                    "raw": as_raw_bytes(att.raw),
                    "mimetype": att.mimetype or "application/pdf",
                    "res_model": target_model,
                    "res_id": target_id,
                    "company_id": company.id,
                }
            )
            created_doc = Doc.create(
                {
                    "name": doc_label,
                    "type": "binary",
                    "folder_id": folder.id,
                    "attachment_id": cloned_att.id,
                    "tag_ids": tag_cmds,
                    "res_model": target_model,
                    "res_id": target_id,
                    "partner_id": employee.work_contact_id.id
                    if employee.work_contact_id
                    else False,
                    "owner_id": owner.id if owner else False,
                    "company_id": company.id,
                    "access_internal": "none",
                    "access_via_link": "view",
                    "is_access_via_link_hidden": False,
                }
            )
            if created_doc.access_ids:
                created_doc.access_ids.unlink()
            known_keys.add((doc_label, att.checksum))

    def _generate_completed_documents(self) -> object:
        self.ensure_one()
        attachments = super()._generate_completed_documents()
        self._archive_completed_hr_documents(attachments=attachments)
        return attachments

    def _sign(self):
        outcome = super()._sign()
        for req in self.sudo().filtered(lambda r: r.state == "signed"):
            req._archive_completed_hr_documents()
        return outcome
