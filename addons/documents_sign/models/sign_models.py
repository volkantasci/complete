# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models
from odoo import fields as of

_DOC_MODEL = "documents.document"


def _grant_completed_sign_access(sign_request, primary_partner=None) -> None:
    """Archive access rights without downgrading existing edit grants and assign signer contact."""
    Doc = sign_request.env[_DOC_MODEL].sudo().with_context(no_document=True)
    Access = sign_request.env["documents.access"].sudo()
    docs = Doc.search(
        [
            ("res_model", "=", "sign.request"),
            ("res_id", "=", sign_request.id),
            ("type", "!=", "folder"),
        ]
    )
    if not docs:
        return
    viewer_partners = sign_request.sudo().request_item_ids.mapped("partner_id")
    if sign_request.sudo().create_uid.partner_id:
        viewer_partners |= sign_request.sudo().create_uid.partner_id
    contact = primary_partner or sign_request.sudo().request_item_ids[:1].partner_id
    for doc in docs:
        if contact:
            doc.write({"partner_id": contact.id})
        for partner in viewer_partners:
            if not partner:
                continue
            existing = doc.access_ids.filtered(lambda a, p=partner.id: a.partner_id.id == p)
            if not existing:
                Access.create({"document_id": doc.id, "partner_id": partner.id, "role": "view"})


class HubSignTemplate(models.Model):
    _inherit = "sign.template"

    folder_id = of.Many2one(
        comodel_name=_DOC_MODEL,
        string="Documents folder",
        domain=[("shortcut_document_id", "=", False), ("type", "=", "folder")],
        default=lambda self: self.env.ref(
            "documents_sign.document_sign_folder", raise_if_not_found=False
        ),
        help="Workspace folder where completed signed copies and certificates will be archived.",
    )
    documents_tag_ids = of.Many2many(
        comodel_name="documents.tag",
        relation="sign_template_documents_tag_rel",
        column1="template_id",
        column2="tag_id",
        string="Documents tags",
    )
    source_document_ids = of.Many2many(
        comodel_name=_DOC_MODEL,
        relation="sign_template_source_doc_rel",
        column1="template_id",
        column2="document_id",
        string="Originating Documents",
        copy=False,
    )


class HubSignDocumentLine(models.Model):
    _inherit = "sign.document"

    @api.model_create_multi
    def create(self, vals_list):
        Attachment = self.env["ir.attachment"].sudo().with_context(no_document=True)
        has_original_col = "original_id" in Attachment._fields
        prepared = []
        for raw_vals in vals_list:
            vals = dict(raw_vals)
            att_id = vals.get("attachment_id")
            if att_id:
                att = Attachment.browse(att_id).exists()
                if att and att.res_model and att.res_model != "sign.document":
                    copy_vals = {"res_model": "sign.document", "res_id": 0}
                    if has_original_col:
                        copy_vals["original_id"] = att.original_id.id or att.id
                    dup = att.copy(copy_vals)
                    vals["attachment_id"] = dup.id
            prepared.append(vals)
        created = super(HubSignDocumentLine, self.with_context(no_document=True)).create(prepared)
        for line in created:
            if line.attachment_id and (
                line.attachment_id.res_model != "sign.document" or not line.attachment_id.res_id
            ):
                line.attachment_id.sudo().with_context(no_document=True).write(
                    {"res_model": "sign.document", "res_id": line.id}
                )
        return created


class HubSignRequest(models.Model):
    _name = "sign.request"
    _inherit = ["sign.request", "documents.mixin"]

    @api.model
    def _selection_reference_doc(self):
        choices = list(super()._selection_reference_doc())
        if not any(pair[0] == _DOC_MODEL for pair in choices):
            choices.append((_DOC_MODEL, self.env._("Document")))
        return choices

    @api.model_create_multi
    def create(self, vals_list):
        Template = self.env["sign.template"].sudo()
        prepared = []
        for raw_vals in vals_list:
            vals = dict(raw_vals)
            if not vals.get("reference_doc") and vals.get("template_id"):
                tmpl = Template.browse(vals["template_id"]).exists()
                if tmpl and tmpl.folder_id:
                    sources = tmpl.source_document_ids.filtered(lambda d: d.exists())
                    if len(sources) == 1:
                        vals["reference_doc"] = f"documents.document,{sources.id}"
                    else:
                        common_folders = sources.mapped("folder_id")
                        anchor = common_folders if len(common_folders) == 1 else tmpl.folder_id
                        vals["reference_doc"] = f"documents.document,{anchor.id}"
            prepared.append(vals)
        records = super().create(prepared)
        return records

    def _check_create_documents(self) -> bool:
        self.ensure_one()
        return bool(self.sudo().template_id.folder_id)

    def _get_document_folder(self) -> object:
        return self.sudo().template_id.folder_id

    def _get_document_tags(self):
        return self.sudo().template_id.documents_tag_ids

    def _get_document_partner(self) -> object:
        return self.sudo().request_item_ids[:1].partner_id

    def _get_document_members(self) -> dict:
        members = {}
        for partner in self.sudo().request_item_ids.mapped("partner_id"):
            if partner:
                members[partner.id] = "view"
        req_partner = self.sudo().create_uid.partner_id
        if req_partner:
            members[req_partner.id] = "view"
        return members

    def _get_linked_record_action(self):
        self.ensure_one()
        ref = self.reference_doc
        if ref and ref.exists() and ref._name == _DOC_MODEL:
            return {
                "type": "ir.actions.act_url",
                "url": f"/odoo/documents/{ref.access_token}",
                "target": "self",
            }
        parent_action = super()._get_linked_record_action()
        return parent_action

    def _generate_completed_documents(self) -> object:
        self.ensure_one()
        attachments = super(
            HubSignRequest, self.with_context(no_document=False)
        )._generate_completed_documents()
        if self.sudo().template_id.folder_id and attachments:
            attachments.with_context(no_document=False)._create_document()
            _grant_completed_sign_access(self)
        return attachments

    def _send_completed_document(self):
        self.ensure_one()
        outcome = super(
            HubSignRequest, self.with_context(no_document=True)
        )._send_completed_document()
        return outcome


class HubSignRequestItem(models.Model):
    _SIGN_ITEM_MODEL = "sign.request.item"
    _inherit = _SIGN_ITEM_MODEL

    def _sign(self, signature_values, frame_values=None):
        outcome = super()._sign(signature_values, frame_values=frame_values)
        for item in self:
            if item.sign_request_id.state == "signed":
                _grant_completed_sign_access(item.sign_request_id, primary_partner=item.partner_id)
        return outcome


class HubSignSendRequestWizard(models.TransientModel):
    _SIGN_SEND_MODEL = "sign.send.request"
    _inherit = _SIGN_SEND_MODEL

    document_attachment_ids = of.Many2many(
        comodel_name=_DOC_MODEL,
        relation="sign_send_request_document_rel",
        column1="wizard_id",
        column2="document_id",
        string="Attach from Documents",
        domain="[('type', '=', 'binary'), ('shortcut_document_id', '=', False)]",
    )

    def create_request(self, *args, **kwargs):
        request_rec = super().create_request(*args, **kwargs)
        if self.document_attachment_ids and isinstance(request_rec, models.BaseModel):
            for doc in self.document_attachment_ids:
                if doc.attachment_id:
                    doc.attachment_id.sudo().with_context(no_document=True).copy(
                        {"res_model": "sign.request", "res_id": request_rec.id}
                    )
        return request_rec
