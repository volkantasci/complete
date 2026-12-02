# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class CompleteDocumentsAttachment(models.Model):
    _inherit = "ir.attachment"

    document_ids = fields.One2many("documents.document", "attachment_id", string="Linked Documents")
    linked_document_id = fields.Many2one(
        "documents.document", string="Primary Document", compute="_calc_linked_document"
    )

    def _calc_linked_document(self):
        for att in self:
            att.linked_document_id = att.document_ids[:1]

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
            # Fallback copy if binary is non-PDF or pypdf unavailable
            for spec in new_files:
                created |= self.copy({"name": spec.get("name") or f"split_{self.name}"})
        return created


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
        string="Trash Retention (Days)",
        config_parameter="documents.deletion_delay",
        default=30,
    )
