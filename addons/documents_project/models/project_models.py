# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import SUPERUSER_ID, Command, api, models
from odoo import fields as of
from odoo.exceptions import ValidationError

_DOC_MODEL = "documents.document"


def _internal_access_for_visibility(privacy: str | bool) -> str:
    return "edit" if privacy in ("employees", "portal") else "none"


def _clone_folder_tree(env, src_folder, dest_parent, src_project, dest_project):
    """Deep-copy a project folder subtree and re-link files referencing src_project."""
    Doc = (
        env[_DOC_MODEL]
        .with_user(SUPERUSER_ID)
        .sudo()
        .with_context(no_document=True, documents_skip_audit=True)
    )
    Att = env["ir.attachment"].sudo().with_context(no_document=True)
    cloned_root = Doc.create(
        {
            "name": dest_project.name if dest_parent else src_folder.name,
            "type": "folder",
            "folder_id": dest_parent.id if dest_parent else src_folder.folder_id.id,
            "company_id": dest_project.company_id.id or False,
            "access_internal": _internal_access_for_visibility(dest_project.privacy_visibility),
            "access_via_link": src_folder.access_via_link,
            "pinned_action_ids": [Command.set(src_folder.sudo().pinned_action_ids.ids)],
            "owner_id": False,
            "res_model": "project.project" if dest_parent else False,
            "res_id": dest_project.id if dest_parent else 0,
        }
    )

    def _copy_children(origin_folder, target_folder):
        children = Doc.search([("folder_id", "=", origin_folder.id), ("active", "=", True)])
        for child in children:
            if child.type == "folder":
                sub_copy = Doc.create(
                    {
                        "name": child.name,
                        "type": "folder",
                        "folder_id": target_folder.id,
                        "company_id": dest_project.company_id.id or False,
                        "access_internal": target_folder.access_internal,
                        "access_via_link": child.access_via_link,
                        "pinned_action_ids": [Command.set(child.sudo().pinned_action_ids.ids)],
                        "owner_id": False,
                    }
                )
                _copy_children(child, sub_copy)
            else:
                new_model = child.res_model
                new_res_id = child.res_id
                if child.res_model == "project.project" and child.res_id == src_project.id:
                    new_model = "project.project"
                    new_res_id = dest_project.id
                elif child.res_model == "project.task":
                    new_model = "project.project"
                    new_res_id = dest_project.id
                new_att_id = False
                if child.attachment_id:
                    dup_att = Att.browse(child.attachment_id.id).copy(
                        {"res_model": new_model or False, "res_id": new_res_id or 0}
                    )
                    new_att_id = dup_att.id
                child_vals = {
                    "name": child.name,
                    "type": child.type,
                    "url": child.url,
                    "folder_id": target_folder.id,
                    "attachment_id": new_att_id,
                    "res_model": new_model or False,
                    "res_id": new_res_id or 0,
                    "company_id": dest_project.company_id.id or False,
                    "partner_id": dest_project.partner_id.id or child.partner_id.id or False,
                    "access_internal": target_folder.access_internal,
                    "access_via_link": child.access_via_link,
                    "tag_ids": [Command.set(child.tag_ids.ids)],
                    "owner_id": False,
                }
                if "handler" in Doc._fields and child.handler:
                    child_vals["handler"] = child.handler
                Doc.create(child_vals)

    _copy_children(src_folder, cloned_root)
    return cloned_root


class HubProject(models.Model):
    _name = "project.project"
    _inherit = ["project.project", "documents.mixin"]

    _documents_record_folder_field_name = "documents_folder_id"

    documents_folder_id = of.Many2one(
        comodel_name=_DOC_MODEL,
        string="Documents Folder",
        copy=False,
        index="btree_not_null",
        domain=(
            "[('type', '=', 'folder'), ('shortcut_document_id', '=', False), "
            "('company_id', 'in', (company_id, False))]"
        ),
        help="Workspace folder used to organize files for this project and all of its tasks.",
    )
    document_count = of.Integer(string="Documents", compute="_compute_document_count")
    document_ids = of.One2many(
        comodel_name=_DOC_MODEL,
        string="Project Documents",
        compute="_compute_document_ids",
    )
    documents_folder_user_permission = of.Selection(
        related="documents_folder_id.user_permission",
        string="Folder Permission",
    )

    def _get_documents_domain(self) -> list:
        self.ensure_one()
        task_ids = self.env["project.task"].sudo().search([("project_id", "=", self.id)]).ids
        branches = [
            "&",
            ("res_model", "=", "project.project"),
            ("res_id", "=", self.id),
        ]
        if task_ids:
            branches = (
                ["|"]
                + branches
                + [
                    "&",
                    ("res_model", "=", "project.task"),
                    ("res_id", "in", task_ids),
                ]
            )
        if self.documents_folder_id:
            branches = (
                ["|"]
                + branches
                + [
                    ("folder_id", "child_of", self.documents_folder_id.id),
                ]
            )
        return [("type", "!=", "folder"), ("active", "=", True)] + branches

    def _compute_document_ids(self) -> None:
        Doc = self.env[_DOC_MODEL]
        for proj in self:
            proj.document_ids = Doc.search(proj._get_documents_domain()) if proj.id else Doc

    def _compute_document_count(self) -> None:
        Doc = self.env[_DOC_MODEL]
        for proj in self:
            proj.document_count = Doc.search_count(proj._get_documents_domain()) if proj.id else 0

    def _check_create_documents(self) -> bool:
        self.ensure_one()
        return bool(self.sudo().documents_folder_id)

    def _get_document_folder(self) -> object:
        return self.sudo().documents_folder_id

    def _get_document_partner(self) -> object:
        return self.partner_id

    def _get_document_vals_access_rights(self) -> dict:
        folder = self.sudo().documents_folder_id
        if not folder:
            return {"access_internal": _internal_access_for_visibility(self.privacy_visibility)}
        return {
            "access_internal": folder.access_internal,
            "access_via_link": folder.access_via_link,
        }

    def _sync_project_folder_permissions(self, removed_partner_ids: set[int] | None = None) -> None:
        Doc = self.env[_DOC_MODEL].sudo().with_context(no_document=True)
        Access = self.env["documents.access"].sudo()
        for proj in self.sudo():
            folder = proj.documents_folder_id
            if not folder:
                continue
            internal_role = _internal_access_for_visibility(proj.privacy_visibility)
            folder_vals = {"access_internal": internal_role}
            if folder.access_internal != internal_role:
                folder.write(folder_vals)
            children = Doc.search([("folder_id", "child_of", folder.id), ("id", "!=", folder.id)])
            if children:
                children.write({"access_internal": internal_role})
            if proj.privacy_visibility in ("invited_users", "followers"):
                member_partners = proj.allowed_internal_user_ids.mapped("partner_id").ids
                for pid in member_partners:
                    existing = folder.access_ids.filtered(lambda a, p=pid: a.partner_id.id == p)
                    if existing:
                        if any(g.role != "edit" for g in existing):
                            existing.write({"role": "edit"})
                    else:
                        Access.create({"document_id": folder.id, "partner_id": pid, "role": "edit"})
                if removed_partner_ids:
                    to_drop = removed_partner_ids - set(member_partners)
                    if to_drop:
                        folder.access_ids.filtered(
                            lambda a, d=to_drop: a.partner_id.id in d and a.role == "edit"
                        ).unlink()

    def _create_missing_folders(self) -> None:
        Doc = (
            self.env[_DOC_MODEL]
            .with_user(SUPERUSER_ID)
            .sudo()
            .with_context(documents_skip_audit=True, no_document=True)
        )
        root_default = self.env.ref(
            "documents_project.document_project_folder", raise_if_not_found=False
        )
        targets = (
            self.sudo().filtered(lambda p: not p.documents_folder_id)
            if self
            else self.sudo()
            .with_context(active_test=False)
            .search([("documents_folder_id", "=", False)])
        )
        for proj in targets:
            parent = (
                proj.company_id.documents_project_folder_id
                if proj.company_id and proj.company_id.documents_project_folder_id
                else root_default
            )
            inherited_actions = self.env["ir.actions.server"].sudo()
            if parent:
                inherited_actions |= parent.sudo().pinned_action_ids
            if root_default:
                inherited_actions |= root_default.sudo().pinned_action_ids
            internal_role = _internal_access_for_visibility(proj.privacy_visibility)
            folder = Doc.create(
                {
                    "name": proj.name or f"Project #{proj.id}",
                    "type": "folder",
                    "folder_id": parent.id if parent else False,
                    "company_id": proj.company_id.id or False,
                    "access_internal": internal_role,
                    "access_via_link": "view" if proj.privacy_visibility == "portal" else "none",
                    "pinned_action_ids": [Command.set(inherited_actions.ids)],
                    "owner_id": False,
                    "res_model": "project.project",
                    "res_id": proj.id,
                }
            )
            proj.with_context(skip_project_folder_write=True).write(
                {"documents_folder_id": folder.id}
            )
            proj._sync_project_folder_permissions()

    @api.constrains("company_id", "documents_folder_id")
    def _check_project_company_matches_folder(self) -> None:
        for proj in self.sudo():
            folder = proj.documents_folder_id
            if folder and folder.company_id and proj.company_id != folder.company_id:
                raise ValidationError(
                    self.env._(
                        "Project '%(project)s' cannot use folder '%(folder)s' from "
                        "company '%(company)s'.",
                        project=proj.display_name,
                        folder=folder.name,
                        company=folder.company_id.name,
                    )
                )

    @api.model_create_multi
    def create(self, vals_list):
        projects = super().create(vals_list)
        if not self.env.context.get("no_create_folder") and not self._disable_folder_creation():
            projects._create_missing_folders()
        return projects

    @api.model
    def _disable_folder_creation(self) -> bool:
        """Return whether project documents folder creation is disabled by setting."""
        return self.env["ir.config_parameter"].sudo().get_bool(
            "documents_project.disable_folder_creation", False
        )

    def write(self, vals):
        if self.env.context.get("skip_project_folder_write"):
            return super().write(vals)
        prev_folders = (
            {p.id: p.sudo().documents_folder_id for p in self}
            if "documents_folder_id" in vals
            else {}
        )
        prev_allowed = (
            {p.id: set(p.sudo().allowed_internal_user_ids.mapped("partner_id").ids) for p in self}
            if "allowed_internal_user_ids" in vals
            else {}
        )
        outcome = super().write(vals)
        if len(self) == 1 and vals.get("name"):
            folder = self.sudo().documents_folder_id
            if folder and len(folder.project_ids.with_context(active_test=False)) == 1:
                folder.with_context(no_document=True).write({"name": vals["name"]})
        if "documents_folder_id" in vals:
            Doc = self.env[_DOC_MODEL].sudo().with_context(no_document=True)
            for proj in self.sudo():
                old_f = prev_folders.get(proj.id)
                new_f = proj.documents_folder_id
                if old_f and new_f and old_f != new_f:
                    root_children = Doc.search([("folder_id", "=", old_f.id)])
                    if root_children:
                        root_children.write({"folder_id": new_f.id})
        if "privacy_visibility" in vals or "allowed_internal_user_ids" in vals:
            for proj in self:
                before = prev_allowed.get(proj.id, set())
                after = set(proj.sudo().allowed_internal_user_ids.mapped("partner_id").ids)
                proj._sync_project_folder_permissions(removed_partner_ids=before - after)
        return outcome

    def _change_privacy_visibility(self, new_visibility):
        outcome = super()._change_privacy_visibility(new_visibility)
        self._sync_project_folder_permissions()
        return outcome

    def copy(self, default=None):
        src_list = list(self)
        allow_copy = not self.env.context.get("no_create_folder")
        copies = super(HubProject, self.with_context(no_create_folder=True)).copy(default=default)
        root_default = self.env.ref(
            "documents_project.document_project_folder", raise_if_not_found=False
        )
        for src, dup in zip(src_list, copies, strict=True):
            src_folder = src.sudo().documents_folder_id
            if not allow_copy or not src_folder:
                continue
            if not dup.sudo().documents_folder_id:
                parent = (
                    dup.company_id.documents_project_folder_id
                    if dup.company_id and dup.company_id.documents_project_folder_id
                    else root_default
                )
                cloned = _clone_folder_tree(self.env, src_folder, parent, src, dup)
                dup.sudo().with_context(skip_project_folder_write=True).write(
                    {"documents_folder_id": cloned.id}
                )
        return copies

    @api.ondelete(at_uninstall=False)
    def _archive_folder_on_projects_unlinked(self) -> None:
        root_default = self.env.ref(
            "documents_project.document_project_folder", raise_if_not_found=False
        )
        dying_ids = set(self.ids)
        folders = self.sudo().mapped("documents_folder_id")
        for folder in folders:
            if root_default and folder.id == root_default.id:
                continue
            remaining = folder.with_context(active_test=False).project_ids.filtered(
                lambda p, gone=dying_ids: p.id not in gone
            )
            if not remaining:
                folder.with_context(no_document=True).write(
                    {"res_model": False, "res_id": 0, "active": False}
                )

    def _toggle_template_folder_active(self, active_flag: bool) -> None:
        root_default = self.env.ref(
            "documents_project.document_project_folder", raise_if_not_found=False
        )
        for proj in self.sudo():
            folder = proj.documents_folder_id.with_context(active_test=False)
            if folder and (not root_default or folder.id != root_default.id):
                folder.with_context(no_document=True).write({"active": active_flag})

    def template_to_project_confirmation_callback(self, callbacks):
        super().template_to_project_confirmation_callback(callbacks)
        self._toggle_template_folder_active(True)


class HubProjectTask(models.Model):
    _name = "project.task"
    _inherit = ["project.task", "documents.mixin"]

    def _check_create_documents(self) -> bool:
        self.ensure_one()
        return bool(self.sudo().project_id.documents_folder_id)

    def _get_document_folder(self) -> object:
        return self.sudo().project_id.documents_folder_id

    def _get_document_partner(self) -> object:
        return self.partner_id or self.project_id.partner_id

    def _get_document_vals_access_rights(self) -> dict:
        folder = self.sudo().project_id.documents_folder_id
        if not folder:
            return {}
        return {
            "access_internal": folder.access_internal,
            "access_via_link": folder.access_via_link,
        }
