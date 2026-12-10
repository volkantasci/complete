# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models
from odoo.exceptions import AccessError, UserError

_DOC_MODEL = "documents.document"


class HubHrDocument(models.Model):
    _inherit = _DOC_MODEL

    @api.model
    def _get_unauthorized_root_document_owners_sudo(self) -> object:
        disallowed = super()._get_unauthorized_root_document_owners_sudo()
        if not disallowed:
            return disallowed
        employee_users = (
            self.env["hr.employee"]
            .sudo()
            .search([("user_id", "in", disallowed.ids)])
            .mapped("user_id")
        )
        return disallowed - employee_users

    def _raise_if_used_folder(self) -> None:
        super()._raise_if_used_folder()
        folder_ids = self.filtered(lambda d: d.type == "folder").ids
        if not folder_ids:
            return
        Emp = self.env["hr.employee"].sudo().with_context(active_test=False)
        direct = Emp.search([("hr_employee_folder_id", "in", folder_ids)], limit=1)
        if direct:
            raise UserError(
                self.env._(
                    "Folder '%s' belongs to an employee directory and cannot be deleted.",
                    direct.hr_employee_folder_id.name,
                )
            )
        all_emp_paths = Emp.search([("hr_employee_folder_id", "!=", False)]).mapped(
            "hr_employee_folder_id.parent_path"
        )
        for fid in folder_ids:
            marker = f"/{fid}/"
            prefix = f"{fid}/"
            if any(path and (path.startswith(prefix) or marker in path) for path in all_emp_paths):
                folder_rec = self.sudo().browse(fid)
                raise UserError(
                    self.env._(
                        "Folder '%s' contains active employee directories and cannot be deleted.",
                        folder_rec.name,
                    )
                )

    def _is_inaccessible_employee_folder(self, folder_rec) -> bool:
        user = self.env.user
        if (
            self.env.su
            or user.has_group("base.group_system")
            or user.has_group("documents.group_documents_manager")
            or user.has_group("hr.group_hr_user")
        ):
            return False
        if not folder_rec or folder_rec.type != "folder":
            return False
        owner_emp = (
            self.env["hr.employee"]
            .sudo()
            .with_context(active_test=False)
            .search([("hr_employee_folder_id", "parent_of", folder_rec.id)], limit=1)
        )
        if not owner_emp:
            return False
        return owner_emp.user_id.id != user.id

    @api.model
    def get_workspace_data(
        self,
        folder_key="COMPANY",
        search_query="",
        tag_ids=None,
        token=None,
        search_field=None,
        no_shortcuts=False,
        **kwargs,
    ):
        if isinstance(folder_key, int) or (isinstance(folder_key, str) and folder_key.isdigit()):
            target = self.sudo().browse(int(folder_key)).exists()
            if target and self._is_inaccessible_employee_folder(target):
                raise AccessError(
                    self.env._("You are not permitted to access another employee's folder.")
                )
        payload = super().get_workspace_data(
            folder_key=folder_key,
            search_query=search_query,
            tag_ids=tag_ids,
            token=token,
            search_field=search_field,
            no_shortcuts=no_shortcuts,
            **kwargs,
        )
        return payload
