# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class CompleteDocumentsMixin(models.AbstractModel):
    _name = "documents.mixin"
    _description = "Documents Record Centralization Mixin"

    _documents_record_folder_field_name = ""

    document_count = fields.Integer(string="Documents Count", compute="_compute_document_count")

    # ------------------------------------------------------------------
    # Record-bound folder linking (R4)
    # ------------------------------------------------------------------

    def _documents_link_folders(self):
        field_name = self._documents_record_folder_field_name
        if not field_name or field_name not in self._fields:
            return
        for rec in self:
            folder = rec[field_name]
            if not folder:
                continue
            folder_sudo = folder.sudo()
            if folder_sudo.type != "folder" or folder_sudo.shortcut_document_id:
                raise UserError(_("Only regular folders can be linked to '%s'.", rec.display_name))
            if (
                folder_sudo.res_model
                and folder_sudo.res_id
                and (folder_sudo.res_model != rec._name or folder_sudo.res_id != rec.id)
            ):
                raise UserError(
                    _(
                        "Folder '%(folder)s' is already linked to another record.",
                        folder=folder_sudo.name,
                    )
                )
            if folder_sudo.res_model != rec._name or folder_sudo.res_id != rec.id:
                folder_sudo.with_context(no_document=True).write(
                    {"res_model": rec._name, "res_id": rec.id}
                )

    def _check_documents_folder_not_bridge_folder(self):
        """Refuse binding a company bridge folder to a record folder field."""
        field_name = self._documents_record_folder_field_name
        if not field_name or field_name not in self._fields:
            return
        used_ids = set()
        companies = (
            self.env["res.company"].sudo().with_context(active_test=False).search([])
        )
        for company in companies:
            company_fields = self.env["res.company"]._fields
            for fname in company_fields:
                field = company_fields[fname]
                if field.type != "many2one" or field.comodel_name != "documents.document":
                    continue
                folder = company[fname]
                if folder:
                    used_ids.add(folder.id)
        for rec in self:
            folder = rec[field_name]
            if folder and folder.id in used_ids:
                raise ValidationError(
                    _(
                        "Folder '%(folder)s' is reserved for company documents "
                        "settings and cannot be bound to '%(record)s'.",
                        folder=folder.sudo().name,
                        record=rec.display_name,
                    )
                )

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        if records._documents_record_folder_field_name:
            records._check_documents_folder_not_bridge_folder()
            records._documents_link_folders()
        return records

    def write(self, vals):
        field_name = self._documents_record_folder_field_name
        old_folders = {}
        if field_name and field_name in vals and field_name in self._fields:
            old_folders = {rec.id: rec[field_name].sudo() for rec in self if rec[field_name]}
        res = super().write(vals)
        if field_name and field_name in vals and field_name in self._fields:
            self._check_documents_folder_not_bridge_folder()
            for rec in self:
                prev = old_folders.get(rec.id)
                curr = rec[field_name].sudo()
                if prev and prev != curr and prev.res_model == rec._name and prev.res_id == rec.id:
                    prev.with_context(no_document=True).write({"res_model": False, "res_id": 0})
            self._documents_link_folders()
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_reset_linked_record(self):
        if not self.ids:
            return
        linked = (
            self.env["documents.document"]
            .sudo()
            .with_context(active_test=False)
            .search(
                [
                    ("res_model", "=", self._name),
                    ("res_id", "in", self.ids),
                    ("type", "!=", "folder"),
                ]
            )
        )
        if linked:
            linked.with_context(no_document=True).write({"res_model": False, "res_id": 0})

    # ------------------------------------------------------------------
    # Counts & Workspace Launch
    # ------------------------------------------------------------------

    def _get_documents_domain(self):
        self.ensure_one()
        return [
            ("res_model", "=", self._name),
            ("res_id", "=", self.id),
            ("type", "!=", "folder"),
        ]

    def _compute_document_count(self):
        doc_model = self.env["documents.document"]
        for rec in self:
            rec.document_count = doc_model.search_count(rec._get_documents_domain())

    def _calc_linked_doc_count(self):
        return self._compute_document_count()

    # ------------------------------------------------------------------
    # Overridable Centralization Hooks (W1)
    # ------------------------------------------------------------------

    def _check_create_documents(self):
        return False

    def _get_document_folder(self):
        return self.env["documents.document"]

    def _get_document_tags(self):
        return self.env["documents.tag"]

    def _get_document_owner(self):
        return self.env["res.users"]

    def _get_document_partner(self):
        return self.env["res.partner"]

    def _get_document_vals_access_rights(self):
        return {}

    def _get_document_members(self):
        """Return mapping {partner_record_or_id: role ('view'|'edit')}."""
        return {}

    def _get_document_vals(self, attachment):
        self.ensure_one()
        folder = self._get_document_folder()
        if not folder:
            return {}
        owner = self._get_document_owner()
        partner = self._get_document_partner()
        tags = self._get_document_tags()
        company_id = False
        if "company_id" in self._fields and self.company_id:
            company_id = self.company_id.id
        elif folder.company_id:
            company_id = folder.company_id.id
        vals = {
            "name": attachment.name or self.display_name,
            "type": "binary",
            "attachment_id": attachment.id,
            "folder_id": folder.id,
            "res_model": self._name,
            "res_id": self.id,
            "owner_id": owner.id if owner else False,
            "partner_id": partner.id if partner else False,
            "company_id": company_id,
            "tag_ids": [(6, 0, tags.ids)] if tags else [],
        }
        access_vals = self._get_document_vals_access_rights()
        if access_vals:
            vals.update(access_vals)
        elif folder:
            vals.setdefault("access_internal", folder.access_internal)
            vals.setdefault("access_via_link", folder.access_via_link)
            vals.setdefault("is_access_via_link_hidden", folder.is_access_via_link_hidden)
        return vals

    def _prepare_document_create_values_for_linked_records(self, attachment):
        vals = self._get_document_vals(attachment)
        if not vals:
            return {}, {}
        members = self._get_document_members() or {}
        return vals, members

    def action_open_documents(self):
        self.ensure_one()
        folder = self._get_document_folder()
        tags = self._get_document_tags()
        domain = self._get_documents_domain()
        ctx = {
            "default_res_model": self._name,
            "default_res_id": self.id,
            "documents_linked_records_domain": domain,
        }
        if folder:
            ctx["searchpanel_default_user_folder_id"] = folder.id
            ctx["default_folder_id"] = folder.id
        if tags:
            ctx["searchpanel_default_tag_ids"] = tags.ids
        return {
            "type": "ir.actions.act_window",
            "name": _("Documents"),
            "res_model": "documents.document",
            "view_mode": "kanban,list,activity",
            "views": [(False, "kanban"), (False, "list"), (False, "activity")],
            "domain": domain,
            "context": ctx,
        }
