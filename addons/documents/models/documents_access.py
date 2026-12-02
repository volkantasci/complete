# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models


class CompleteDocumentsAccess(models.Model):
    _name = "documents.access"
    _description = "Document Sharing Access Grant"
    _order = "id desc"

    document_id = fields.Many2one(
        "documents.document", string="Document", required=True, index=True, ondelete="cascade"
    )
    partner_id = fields.Many2one("res.partner", string="Contact", index=True, ondelete="cascade")
    group_id = fields.Many2one(
        "res.group.functional", string="Group", index=True, ondelete="cascade"
    )
    role = fields.Selection(
        [("view", "Viewer"), ("edit", "Editor")],
        string="Role",
        default="view",
        required=True,
    )
    last_access_date = fields.Datetime(string="Last Accessed")
    expiration_date = fields.Datetime(string="Expires On")

    @api.autovacuum
    def _gc_expired_accesses(self):
        expired = self.search(
            [("expiration_date", "!=", False), ("expiration_date", "<", fields.Datetime.now())]
        )
        expired.unlink()


class CompleteDocumentsAccessTracking(models.Model):
    _name = "documents.access.tracking"
    _description = "Deferred Document Access Change Audit"
    _order = "create_date asc, id asc"

    changes = fields.Text(string="Access Changes", required=True)
    documents = fields.Char(string="Document IDs", required=True)
    user_id = fields.Many2one("res.users", string="Changed By", default=lambda self: self.env.user)

    @api.model
    def _cron_flush_access_logs(self):
        pending = self.search([], limit=200)
        doc_model = self.env["documents.document"].sudo()
        for row in pending:
            doc_ids = [int(x) for x in (row.documents or "").split(",") if x.strip().isdigit()]
            docs = doc_model.browse(doc_ids).exists()
            for doc in docs:
                doc.message_post(
                    body=_("Access permissions updated: %s", row.changes),
                    subtype_xmlid="mail.mt_note",
                )
        pending.unlink()
        return True
