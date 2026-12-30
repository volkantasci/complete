# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models


def _apply_member_grants(doc_sudo, members):
    """Ensure explicit partner grants specified by _get_document_members exist on doc_sudo."""
    if not members:
        return
    Access = doc_sudo.env["documents.access"].sudo()
    for partner_key, role in members.items():
        if not partner_key or role not in ("view", "edit"):
            continue
        pid = partner_key.id if hasattr(partner_key, "id") else int(partner_key)
        if not pid:
            continue
        existing = doc_sudo.access_ids.filtered(lambda a, p=pid: a.partner_id.id == p)
        if existing:
            if role == "edit" and any(g.role != "edit" for g in existing):
                existing.write({"role": "edit"})
        else:
            Access.create({"document_id": doc_sudo.id, "partner_id": pid, "role": role})


class CompleteDocumentsAttachment(models.Model):
    _inherit = "ir.attachment"

    document_ids = fields.One2many("documents.document", "attachment_id", string="Linked Documents")
    linked_document_id = fields.Many2one(
        "documents.document", string="Primary Document", compute="_calc_linked_document"
    )

    def _calc_linked_document(self):
        for att in self:
            att.linked_document_id = att.document_ids[:1]

    def _create_document(self, vals=None):
        """Create documents.document rows for attachments on documents.mixin targets."""
        created = self.env["documents.document"].sudo()
        if self.env.context.get("no_document"):
            return created
        Doc = self.env["documents.document"].sudo().with_context(no_document=True)
        for att in self:
            res_model = (vals or {}).get("res_model", att.res_model)
            res_id = (vals or {}).get("res_id", att.res_id)
            res_field = (vals or {}).get("res_field", att.res_field)
            if not res_model or not res_id or res_field or res_model == "documents.document":
                continue
            if res_model not in self.env:
                continue
            model_env = self.env[res_model]
            if not hasattr(model_env, "_check_create_documents"):
                continue
            target = model_env.sudo().browse(res_id).exists()
            if not target:
                continue
            # Evaluate centralization toggle preserving current active user context
            target_ctx = target.with_user(self.env.user)
            try:
                enabled = target_ctx._check_create_documents()
            except Exception:
                enabled = target._check_create_documents()
            if not enabled:
                continue
            already = Doc.with_context(active_test=False).search(
                [
                    ("attachment_id", "=", att.id),
                    ("res_model", "=", res_model),
                    ("res_id", "=", res_id),
                ],
                limit=1,
            )
            if already:
                continue
            doc_vals, members = target_ctx._prepare_document_create_values_for_linked_records(att)
            if not doc_vals or not doc_vals.get("folder_id"):
                continue
            doc = Doc.create(doc_vals)
            _apply_member_grants(doc, members)
            created |= doc
        return created

    @api.model_create_multi
    def create(self, vals_list):
        attachments = super().create(vals_list)
        if not self.env.context.get("no_document"):
            attachments._create_document()
        return attachments

    def write(self, vals):
        reassigned = ("res_model" in vals or "res_id" in vals) and not self.env.context.get(
            "no_document"
        )
        previous = {}
        if reassigned:
            previous = {att.id: (att.res_model, att.res_id) for att in self}
        result = super().write(vals)
        if reassigned:
            changed = self.filtered(lambda a: previous.get(a.id) != (a.res_model, a.res_id))
            if changed:
                changed._create_document()
        return result

    def copy(self, default=None):
        return super(CompleteDocumentsAttachment, self.with_context(no_document=True)).copy(
            default=default
        )

    @api.ondelete(at_uninstall=False)
    def unlink_archive_document(self):
        if self.env.context.get("documents_unlinking_doc") or not self.ids:
            return
        Doc = self.env["documents.document"].sudo().with_context(active_test=False)
        linked_docs = Doc.search([("attachment_id", "in", self.ids)])
        if not linked_docs:
            return
        for att in self:
            docs_for_att = linked_docs.filtered(lambda d, aid=att.id: d.attachment_id.id == aid)
            if not docs_for_att:
                continue
            raw_data = att.sudo().raw or b""
            backup = (
                self.env["ir.attachment"]
                .sudo()
                .with_context(no_document=True)
                .create(
                    {
                        "name": att.name or _("Archived File"),
                        "type": att.type or "binary",
                        "raw": raw_data,
                        "mimetype": att.mimetype or "application/octet-stream",
                        "res_model": False,
                        "res_id": 0,
                    }
                )
            )
            for doc in docs_for_att:
                write_vals = {
                    "attachment_id": backup.id,
                    "active": False,
                    "trashed_date": fields.Datetime.now(),
                }
                if doc.res_model and doc.res_id and doc.res_model in self.env:
                    if not self.env[doc.res_model].sudo().browse(doc.res_id).exists():
                        write_vals.update({"res_model": False, "res_id": 0})
                doc.with_context(
                    no_document=True, tracking_disable=True, documents_trashing=True
                ).write(write_vals)
                doc.message_post(
                    body=_(
                        "Original attachment was removed from its source record; "
                        "an unlinked copy has been archived in Trash."
                    ),
                    subtype_xmlid="mail.mt_note",
                )

    def get_documents_operation_add_destination(self):
        """Return default target folder ID or virtual drive root ('MY') when adding to Documents."""
        return "MY"

    def create_document(self, folder_id=False, **extra_vals):
        self.ensure_one()
        vals = {
            "name": self.name,
            "type": "binary",
            "attachment_id": self.id,
            "folder_id": folder_id,
            **extra_vals,
        }
        return self.env["documents.document"].create(vals)

    def _pdf_split(self, new_files=None):
        """Split this PDF attachment into multiple PDF attachments per page specs."""
        self.ensure_one()
        new_files = new_files or []
        created = self.env["ir.attachment"]
        try:
            import io

            from pypdf import PdfReader, PdfWriter

            reader = PdfReader(io.BytesIO(self.raw or b""))
            for spec in new_files:
                writer = PdfWriter()
                for page_idx in spec.get("pages", []):
                    if 0 <= page_idx < len(reader.pages):
                        writer.add_page(reader.pages[page_idx])
                buf = io.BytesIO()
                writer.write(buf)
                created |= self.create(
                    {
                        "name": spec.get("name") or f"split_{self.name}",
                        "type": "binary",
                        "raw": buf.getvalue(),
                        "mimetype": "application/pdf",
                    }
                )
        except Exception:
            for spec in new_files:
                created |= self.copy({"name": spec.get("name") or f"split_{self.name}"})
        return created


class CompleteDocumentsCompany(models.Model):
    _inherit = "res.company"

    def _reset_default_documents_folder_id(self, setting_field, folder_field, default_folder):
        """Restore default centralization folder when a company enables its toggle with none set."""
        for company in self:
            if not company[setting_field]:
                company[folder_field] = False
            elif not company[folder_field]:
                if default_folder and default_folder.exists() and default_folder.active:
                    company[folder_field] = default_folder

    def _get_used_folder_ids_domain(self, folder_ids):
        """Return domain matching companies referencing any folder in folder_ids."""
        folder_field_names = [
            fname
            for fname, field in self._fields.items()
            if field.type == "many2one"
            and field.comodel_name == "documents.document"
        ]
        if not folder_field_names:
            return [("id", "=", 0)]
        domain = [(folder_field_names[0], "in", list(folder_ids))]
        for fname in folder_field_names[1:]:
            domain = ["|", (fname, "in", list(folder_ids))] + domain
        return domain


class CompleteDocumentsServerAction(models.Model):
    _inherit = "ir.actions.server"

    usage = fields.Selection(
        selection_add=[("documents_embedded", "Documents")],
        ondelete={"documents_embedded": "cascade"},
    )


class CompleteDocumentsActivityType(models.Model):
    _inherit = "mail.activity.type"

    folder_id = fields.Many2one(
        "documents.document",
        string="Default Target Folder",
        domain=[("type", "=", "folder")],
    )
    tag_ids = fields.Many2many(
        "documents.tag",
        "mail_activity_type_doc_tag_rel",
        "activity_type_id",
        "tag_id",
        string="Default Document Tags",
    )


class CompleteDocumentsConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    deletion_delay = fields.Integer(
        string="Deletion delay (days)",
        config_parameter="documents.deletion_delay",
        default=30,
    )
