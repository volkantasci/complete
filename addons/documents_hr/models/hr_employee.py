# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models
from odoo import fields as of
from odoo.exceptions import AccessError

from .res_company import _ensure_group_edit_grant

_DOC_MODEL = "documents.document"


def _split_subfolder_names(raw_text: str | bool) -> list[str]:
    if not raw_text:
        return []
    seen = set()
    ordered = []
    for chunk in str(raw_text).split(","):
        cleaned = chunk.strip()
        if cleaned and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            ordered.append(cleaned)
    return ordered


class HubHrEmployee(models.Model):
    _name = "hr.employee"
    _inherit = ["hr.employee", "documents.mixin"]

    _documents_record_folder_field_name = "hr_employee_folder_id"

    hr_employee_folder_id = of.Many2one(
        comodel_name=_DOC_MODEL,
        string="Employee Documents Folder",
        copy=False,
        groups="base.group_system,hr.group_hr_user",
        domain=[("shortcut_document_id", "=", False), ("type", "=", "folder")],
    )
    document_count = of.Integer(
        string="Documents",
        compute="_compute_document_count",
        groups="hr.group_hr_user",
    )

    def _get_reserved_employee_subfolders(self) -> set[str]:
        return set()

    def _generate_employee_documents_folders(self, skip_subfolders: bool = False) -> None:
        Doc = self.env[_DOC_MODEL].sudo().with_context(documents_skip_audit=True, no_document=True)
        for emp in self.sudo():
            company = emp.company_id or self.env.company
            if not company.documents_employee_folder_id:
                company._generate_missing_documents_hr_groups()
                company._generate_employee_documents_main_folders()
            parent = company.documents_employee_folder_id
            if not parent:
                continue
            if not emp.hr_employee_folder_id:
                folder = Doc.create(
                    {
                        "name": emp.name or f"Employee #{emp.id}",
                        "type": "folder",
                        "folder_id": parent.id,
                        "access_internal": "none",
                        "access_via_link": "none",
                        "is_access_via_link_hidden": True,
                        "company_id": company.id,
                        "owner_id": False,
                        "res_model": "hr.employee",
                        "res_id": emp.id,
                    }
                )
                for grp in company._get_documents_employee_folders_editor_groups():
                    _ensure_group_edit_grant(self.env, folder, grp)
                emp.with_context(skip_emp_folder_rename=True).write(
                    {"hr_employee_folder_id": folder.id}
                )
            else:
                for grp in company._get_documents_employee_folders_editor_groups():
                    _ensure_group_edit_grant(self.env, emp.hr_employee_folder_id, grp)
            if not skip_subfolders:
                emp._generate_employee_documents_subfolders()

    def _generate_employee_documents_subfolders(self) -> None:
        Doc = self.env[_DOC_MODEL].sudo().with_context(documents_skip_audit=True, no_document=True)
        for emp in self.sudo():
            root = emp.hr_employee_folder_id
            if not root:
                continue
            company = emp.company_id or self.env.company
            desired = _split_subfolder_names(company.employee_subfolders)
            desired_lower = {name.lower() for name in desired}
            reserved_lower = {name.lower() for name in emp._get_reserved_employee_subfolders()}
            existing_subs = Doc.search([("folder_id", "=", root.id), ("type", "=", "folder")])
            existing_by_lower = {sub.name.lower(): sub for sub in existing_subs if sub.name}
            for seq_idx, name in enumerate(desired, start=10):
                if name.lower() not in existing_by_lower:
                    sub = Doc.create(
                        {
                            "name": name,
                            "type": "folder",
                            "folder_id": root.id,
                            "sequence": seq_idx,
                            "access_internal": "none",
                            "access_via_link": "none",
                            "is_access_via_link_hidden": True,
                            "company_id": company.id,
                            "owner_id": False,
                        }
                    )
                    _ensure_group_edit_grant(self.env, sub, company.documents_hr_group_id)
            for sub in existing_subs:
                low = (sub.name or "").lower()
                if low in desired_lower or low in reserved_lower:
                    continue
                has_items = Doc.with_context(active_test=False).search_count(
                    [("folder_id", "=", sub.id)]
                )
                if not has_items:
                    sub.with_context(_force_unlink_documents=True).unlink()

    def _get_linked_records(self) -> dict[str, set[int]]:
        self.ensure_one()
        mapping: dict[str, set[int]] = {"hr.employee": {self.id}}
        if "hr.version" in self.env and "version_ids" in self._fields:
            version_ids = self.sudo().version_ids.ids
            if version_ids:
                mapping["hr.version"] = set(version_ids)
        return mapping

    def _get_readable_reachable_folders(self, root_folders) -> dict[int, list[int]]:
        """Return {root_folder_id: reachable folder ids} for folders the user can read.

        The sub-tree is built from the readable folders only: the search runs under the
        readable roots and folders are grouped by parent, so a folder the user cannot
        access and every folder below it is excluded from the reachable set.
        """
        Doc = self.env[_DOC_MODEL]
        roots = root_folders.sudo().filtered(lambda f: f and f.user_permission != "none")
        reachable: dict[int, list[int]] = {}
        if not roots:
            return reachable
        candidates = Doc.sudo().search(
            [
                ("type", "=", "folder"),
                ("active", "=", True),
                ("id", "child_of", roots.ids),
            ]
        )
        readable = candidates.filtered(lambda f: f.user_permission != "none")
        by_parent: dict[int, list[int]] = {}
        for folder in readable:
            if folder.folder_id:
                by_parent.setdefault(folder.folder_id.id, []).append(folder.id)
        for root in roots:
            seen = {root.id}
            stack = [root.id]
            while stack:
                parent_id = stack.pop()
                for child_id in by_parent.get(parent_id, []):
                    if child_id not in seen:
                        seen.add(child_id)
                        stack.append(child_id)
            reachable[root.id] = sorted(seen)
        return reachable

    def _get_document_counts(self) -> dict[int, int]:
        counts = {emp.id: 0 for emp in self}
        if not self.ids:
            return counts
        is_privileged = (
            self.env.su
            or self.env.user.has_group("hr.group_hr_user")
            or self.env.user.has_group("documents.group_documents_manager")
            or self.env.user.has_group("base.group_system")
        )
        folder_field_readable = self.env["hr.employee"].has_field_access(
            self._fields["hr_employee_folder_id"], "read"
        )
        folder_map = {}
        if folder_field_readable:
            for emp in self.sudo():
                if emp.hr_employee_folder_id and (is_privileged or emp.user_id == self.env.user):
                    folder_map[emp.id] = emp.hr_employee_folder_id
        reachable_by_root = self._get_readable_reachable_folders(
            self.env[_DOC_MODEL].sudo().browse(sorted({f.id for f in folder_map.values()}))
        )
        pair_rows: list[tuple[int, int]] = []
        for emp_id, folder in folder_map.items():
            for folder_id in reachable_by_root.get(folder.id, []):
                pair_rows.append((int(emp_id), int(folder_id)))
        subtree_doc_ids: dict[int, set[int]] = {eid: set() for eid in counts}
        if pair_rows:
            emp_ids = [row[0] for row in pair_rows]
            fld_ids = [row[1] for row in pair_rows]
            self.env.cr.execute(
                """
                SELECT v.emp_id, d.id
                FROM UNNEST(%s::int[], %s::int[]) AS v(emp_id, folder_id)
                JOIN documents_document d
                  ON d.folder_id = v.folder_id
                 AND d.active IS TRUE
                 AND d.type != 'folder'
                 AND d.shortcut_document_id IS NULL
                """,
                (emp_ids, fld_ids),
            )
            for eid, did in self.env.cr.fetchall():
                subtree_doc_ids[eid].add(did)
        Doc = self.env[_DOC_MODEL].sudo()
        for emp in self.sudo():
            doc_ids = subtree_doc_ids[emp.id]
            for model_name, rec_ids in emp._get_linked_records().items():
                if not rec_ids:
                    continue
                found = Doc.search(
                    [
                        ("active", "=", True),
                        ("type", "!=", "folder"),
                        ("shortcut_document_id", "=", False),
                        ("res_model", "=", model_name),
                        ("res_id", "in", list(rec_ids)),
                    ]
                )
                doc_ids.update(found.ids)
            counts[emp.id] = len(doc_ids)
        return counts

    def _compute_document_count(self) -> None:
        counts = self._get_document_counts()
        for emp in self:
            emp.document_count = counts.get(emp.id, 0)

    def _check_create_documents(self) -> bool:
        self.ensure_one()
        emp = self.sudo()
        if not emp.hr_employee_folder_id:
            emp._generate_employee_documents_folders()
        return bool(emp.hr_employee_folder_id)

    def _get_document_folder(self) -> object:
        return self.sudo().hr_employee_folder_id

    def _get_document_partner(self) -> object:
        return self.sudo().work_contact_id

    def _get_document_vals_access_rights(self) -> dict:
        return {
            "access_internal": "none",
            "access_via_link": "none",
            "is_access_via_link_hidden": True,
        }

    def _get_document_members(self) -> dict:
        contact = self.sudo().work_contact_id
        return {contact.id: "view"} if contact else {}

    def action_open_documents(self) -> dict:
        self.ensure_one()
        user = self.env.user
        emp_sudo = self.sudo()
        allowed = (
            self.env.su
            or user.has_group("hr.group_hr_user")
            or user.has_group("documents.group_documents_manager")
            or user.has_group("base.group_system")
            or emp_sudo.user_id.id == user.id
        )
        if not allowed:
            raise AccessError(
                self.env._("You can only view your own employee Documents directory.")
            )
        if not emp_sudo.hr_employee_folder_id:
            emp_sudo._generate_employee_documents_folders()
        folder = emp_sudo.hr_employee_folder_id
        return {
            "type": "ir.actions.act_window",
            "name": emp_sudo.name,
            "res_model": _DOC_MODEL,
            "view_mode": "kanban,list,activity",
            "views": [(False, "kanban"), (False, "list"), (False, "activity")],
            "domain": [("folder_id", "child_of", folder.id)] if folder else [],
            "context": {
                "default_res_model": "hr.employee",
                "default_res_id": emp_sudo.id,
                "default_folder_id": folder.id if folder else False,
                "searchpanel_default_user_folder_id": folder.id if folder else False,
                "search_default_no_shortcuts": 1,
            },
        }

    @api.model_create_multi
    def create(self, vals_list):
        employees = super().create(vals_list)
        employees._generate_employee_documents_folders()
        return employees

    def write(self, vals):
        outcome = super().write(vals)
        if (
            not self.env.context.get("skip_emp_folder_rename")
            and len(self) == 1
            and "name" in vals
            and vals["name"]
        ):
            folder = self.sudo().hr_employee_folder_id
            if folder:
                folder.with_context(no_document=True).write({"name": vals["name"]})
        return outcome


class HubHrEmployeePublic(models.Model):
    _inherit = "hr.employee.public"

    document_count = of.Integer(
        string="Documents",
        compute="_compute_public_document_count",
    )

    def _compute_public_document_count(self) -> None:
        uid = self.env.uid
        for pub in self:
            if pub.user_id.id == uid or self.env.user.has_group("hr.group_hr_user"):
                pub.document_count = pub.employee_id.sudo().document_count
            else:
                pub.document_count = 0

    def action_see_documents(self) -> dict:
        self.ensure_one()
        if self.user_id.id != self.env.uid and not self.env.user.has_group("hr.group_hr_user"):
            raise AccessError(
                self.env._("You are not authorized to inspect this employee's documents.")
            )
        return self.employee_id.sudo().action_open_documents()
