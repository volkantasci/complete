# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class CompleteDocumentsSharing(models.TransientModel):
    _name = "documents.sharing"
    _description = "Document Sharing Dialog Wizard"

    document_ids = fields.Many2many("documents.document", string="Documents")
    access_internal = fields.Selection(
        [("none", "None"), ("view", "Viewer"), ("edit", "Editor")],
        string="Internal Users Role",
        default="edit",
    )
    access_via_link = fields.Selection(
        [("none", "None"), ("view", "Viewer"), ("edit", "Editor")],
        string="Link Access Role",
        default="none",
    )
    is_access_via_link_hidden = fields.Boolean(string="Require Exact Link")
    invite_mode = fields.Selection(
        [("people", "Add People"), ("groups", "Add Groups")],
        string="Invite Mode",
        default="people",
    )
    invite_partner_ids = fields.Many2many("res.partner", string="Invite Contacts")
    invite_group_ids = fields.Many2many("res.group.functional", string="Invite Groups")
    invite_role = fields.Selection(
        [("view", "Viewer"), ("edit", "Editor")],
        string="Invitation Role",
        default="view",
    )
    invite_notify = fields.Boolean(string="Notify by Email", default=True)
    invite_message = fields.Html(string="Invitation Message")
    access_line_ids = fields.One2many(
        "documents.sharing.access", "sharing_id", string="Current Access Grants"
    )

    def action_apply_sharing(self):
        self.ensure_one()
        partners = {p.id: self.invite_role for p in self.invite_partner_ids}
        groups = {g.id: self.invite_role for g in self.invite_group_ids}
        for line in self.access_line_ids:
            if line.partner_id:
                partners[line.partner_id.id] = (
                    False if line.to_remove else (line.role, line.expiration_date)
                )
            elif line.group_id:
                groups[line.group_id.id] = False if line.to_remove else line.role
        self.document_ids.action_update_access_rights(
            access_internal=self.access_internal,
            access_via_link=self.access_via_link,
            is_access_via_link_hidden=self.is_access_via_link_hidden,
            partners=partners,
            groups=groups,
        )
        return {"type": "ir.actions.act_window_close"}


class CompleteDocumentsSharingAccess(models.TransientModel):
    _name = "documents.sharing.access"
    _description = "Document Sharing Grant Line"

    sharing_id = fields.Many2one(
        "documents.sharing", string="Sharing Session", required=True, ondelete="cascade"
    )
    partner_id = fields.Many2one("res.partner", string="Contact")
    group_id = fields.Many2one("res.group.functional", string="Group")
    role = fields.Selection(
        [("view", "Viewer"), ("edit", "Editor")],
        string="Role",
        default="view",
        required=True,
    )
    expiration_date = fields.Datetime(string="Expiration Date")
    to_remove = fields.Boolean(string="Remove Access", default=False)


class CompleteDocumentsRequestWizard(models.TransientModel):
    _name = "documents.request_wizard"
    _description = "Request a File Wizard"

    name = fields.Char(string="Document Name", required=True)
    requestee_id = fields.Many2one("res.partner", string="Request To")
    folder_id = fields.Many2one(
        "documents.document",
        string="Folder",
        domain=[("type", "=", "folder")],
        required=True,
        default=lambda self: self.env.ref(
            "documents.document_inbox_folder", raise_if_not_found=False
        ),
    )
    activity_type_id = fields.Many2one(
        "mail.activity.type",
        string="Activity Type",
        default=lambda self: self.env.ref(
            "documents.mail_documents_data_md", raise_if_not_found=False
        ),
    )
    activity_date_deadline_range = fields.Integer(string="Due Date In", default=30)
    activity_date_deadline_range_type = fields.Selection(
        [("days", "Days"), ("weeks", "Weeks"), ("months", "Months")],
        string="Due Unit",
        default="days",
        required=True,
    )
    tag_ids = fields.Many2many("documents.tag", string="Tags")
    activity_note = fields.Html(string="Message")
    res_model = fields.Char(string="Source Model")
    res_id = fields.Integer(string="Source Record ID")

    def request_document(self):
        self.ensure_one()
        unit_mult = {"days": 1, "weeks": 7, "months": 30}.get(
            self.activity_date_deadline_range_type, 1
        )
        deadline = fields.Date.today() + timedelta(
            days=max(0, (self.activity_date_deadline_range or 0) * unit_mult)
        )
        doc = self.env["documents.document"].create(
            {
                "name": self.name,
                "type": "request",
                "folder_id": self.folder_id.id,
                "owner_id": self.env.uid,
                "partner_id": self.requestee_id.id,
                "requestee_partner_id": self.requestee_id.id,
                "tag_ids": [(6, 0, self.tag_ids.ids)],
                "res_model": self.res_model or False,
                "res_id": self.res_id or 0,
                "access_via_link": "edit",
            }
        )
        act_type = self.activity_type_id or self.env.ref(
            "documents.mail_documents_data_md", raise_if_not_found=False
        )
        if act_type:
            act = doc.activity_schedule(
                activity_type_id=act_type.id,
                user_id=self.env.uid,
                summary=self.name,
                note=self.activity_note or "",
                date_deadline=deadline,
            )
            doc.request_activity_id = act.id
        if self.requestee_id:
            doc.message_post(
                body=_(
                    "File requested from %(partner)s — Upload link: %(url)s",
                    partner=self.requestee_id.display_name,
                    url=f"/documents/{doc.access_token}",
                ),
                subtype_xmlid="mail.mt_note",
            )
        return doc


class CompleteDocumentsOperation(models.TransientModel):
    _name = "documents.operation"
    _description = "Document Folder Operation Wizard"

    operation = fields.Selection(
        [("move", "Move"), ("copy", "Copy"), ("shortcut", "Create Shortcut")],
        string="Operation",
        default="move",
        required=True,
    )
    document_ids = fields.Many2many("documents.document", string="Selected Documents")
    destination_folder_id = fields.Many2one(
        "documents.document",
        string="Destination Folder",
        domain=[("type", "=", "folder")],
        required=True,
    )
    confirm_acl_change = fields.Boolean(string="Confirm Access Rights Change", default=False)
    acl_warning = fields.Char(string="Access Change Notice", compute="_calc_acl_warning")

    @api.depends("operation", "document_ids", "destination_folder_id")
    def _calc_acl_warning(self):
        for wiz in self:
            if (
                wiz.operation == "move"
                and wiz.destination_folder_id
                and wiz.document_ids.check_acl_diff(wiz.destination_folder_id.id)
            ):
                wiz.acl_warning = _(
                    "Moving into '%s' changes internal or link access rights.",
                    wiz.destination_folder_id.name,
                )
            else:
                wiz.acl_warning = False

    def action_execute(self):
        self.ensure_one()
        if not self.document_ids:
            raise UserError(_("No documents selected."))
        if self.operation == "move":
            if self.acl_warning and not self.confirm_acl_change:
                raise UserError(_("Please confirm the access rights change before moving."))
            self.document_ids.action_move_folder(self.destination_folder_id.id, force=True)
        elif self.operation == "copy":
            for doc in self.document_ids:
                doc.copy({"folder_id": self.destination_folder_id.id})
        elif self.operation == "shortcut":
            self.document_ids.action_create_shortcut(self.destination_folder_id.id)
        return {"type": "ir.actions.act_window_close"}


class CompleteDocumentsLinkWizard(models.TransientModel):
    _name = "documents.link_to_record_wizard"
    _description = "Link Document to Record Wizard"

    document_ids = fields.Many2many("documents.document", string="Documents")
    model_id = fields.Many2one("ir.model", string="Record Model", required=True)
    res_id = fields.Integer(string="Record ID", required=True)

    def action_link(self):
        self.ensure_one()
        if not self.model_id or not self.res_id:
            raise UserError(_("Please select both a model and record ID."))
        self.document_ids.action_link_to_record(self.model_id.model, self.res_id)
        return {"type": "ir.actions.act_window_close"}
