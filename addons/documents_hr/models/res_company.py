# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, api, models
from odoo import fields as of

_DOC_MODEL = "documents.document"


def _ensure_group_edit_grant(env, folder_sudo, group_sudo) -> None:
    if not (folder_sudo and group_sudo):
        return
    Access = env["documents.access"].sudo()
    existing = folder_sudo.access_ids.filtered(lambda a: a.group_id.id == group_sudo.id)
    if existing:
        if any(g.role != "edit" for g in existing):
            existing.write({"role": "edit"})
    else:
        Access.create(
            {
                "document_id": folder_sudo.id,
                "group_id": group_sudo.id,
                "role": "edit",
            }
        )


class HubHrCompany(models.Model):
    _inherit = "res.company"

    documents_employee_folder_id = of.Many2one(
        comodel_name=_DOC_MODEL,
        string="Employees Folder",
        check_company=True,
        domain=[("shortcut_document_id", "=", False), ("type", "=", "folder")],
    )
    employee_subfolders = of.Char(
        string="Employees Subfolders",
        help="Comma-separated subfolder names maintained inside each employee directory.",
    )
    documents_hr_contracts_tags = of.Many2many(
        comodel_name="documents.tag",
        relation="documents_hr_contracts_tags_table",
        column1="company_id",
        column2="tag_id",
        string="Contracts",
    )
    documents_hr_group_id = of.Many2one(
        comodel_name="res.group.functional",
        string="HR Access Group",
        check_company=True,
    )

    def _get_documents_employee_folders_editor_groups(self):
        self.ensure_one()
        return self.documents_hr_group_id

    def _generate_missing_documents_hr_groups(self) -> None:
        FuncGroup = self.env["res.group.functional"].sudo()
        hr_group = self.env.ref("hr.group_hr_user", raise_if_not_found=False)
        for company in self.sudo():
            if company.documents_hr_group_id:
                continue
            label = f"HR ({company.name})"
            members = (
                self.env["res.users"]
                .sudo()
                .search(
                    [
                        ("share", "=", False),
                        ("company_ids", "in", [company.id]),
                        ("all_group_ids", "in", [hr_group.id]),
                    ]
                )
                if hr_group
                else self.env["res.users"]
            )
            group = FuncGroup.search(
                [("name", "=", label), ("company_id", "=", company.id)], limit=1
            )
            if not group:
                group = FuncGroup.create(
                    {
                        "name": label,
                        "company_id": company.id,
                        "user_ids": [Command.set(members.ids)],
                    }
                )
            company.with_context(skip_hr_folder_sync=True).write(
                {"documents_hr_group_id": group.id}
            )

    def _generate_employee_documents_main_folders(self) -> None:
        Doc = self.env[_DOC_MODEL].sudo().with_context(documents_skip_audit=True)
        for company in self.sudo():
            if not company.documents_hr_group_id:
                company._generate_missing_documents_hr_groups()
            if company.documents_employee_folder_id:
                for grp in company._get_documents_employee_folders_editor_groups():
                    _ensure_group_edit_grant(self.env, company.documents_employee_folder_id, grp)
                continue
            folder_name = f"Employees - {company.name}"
            folder = Doc.with_context(active_test=False).search(
                [
                    ("type", "=", "folder"),
                    ("folder_id", "=", False),
                    ("name", "=", folder_name),
                    ("company_id", "=", company.id),
                ],
                limit=1,
            )
            if not folder:
                folder = Doc.create(
                    {
                        "name": folder_name,
                        "type": "folder",
                        "sequence": 25,
                        "access_internal": "none",
                        "access_via_link": "none",
                        "is_access_via_link_hidden": True,
                        "company_id": company.id,
                        "owner_id": False,
                    }
                )
            elif not folder.active:
                folder.write({"active": True})
            for grp in company._get_documents_employee_folders_editor_groups():
                _ensure_group_edit_grant(self.env, folder, grp)
            company.with_context(skip_hr_folder_sync=True).write(
                {"documents_employee_folder_id": folder.id}
            )

    def _get_used_folder_ids_domain(self, folder_ids) -> list:
        base_dom = super()._get_used_folder_ids_domain(folder_ids)
        return ["|", ("documents_employee_folder_id", "in", list(folder_ids))] + list(base_dom)

    @api.model_create_multi
    def create(self, vals_list):
        companies = super().create(vals_list)
        companies._generate_missing_documents_hr_groups()
        companies._generate_employee_documents_main_folders()
        return companies

    def write(self, vals):
        outcome = super().write(vals)
        if self.env.context.get("skip_hr_folder_sync"):
            return outcome
        Emp = self.env["hr.employee"].sudo().with_context(active_test=False)
        if "documents_employee_folder_id" in vals:
            for company in self.sudo():
                new_root = company.documents_employee_folder_id
                if not new_root:
                    continue
                _ensure_group_edit_grant(self.env, new_root, company.documents_hr_group_id)
                emp_folders = Emp.search(
                    [("company_id", "=", company.id), ("hr_employee_folder_id", "!=", False)]
                ).mapped("hr_employee_folder_id")
                if emp_folders:
                    emp_folders.with_context(no_document=True).write(
                        {
                            "folder_id": new_root.id,
                            "access_internal": "none",
                            "access_via_link": "none",
                            "is_access_via_link_hidden": True,
                        }
                    )
        if "employee_subfolders" in vals:
            for company in self.sudo():
                employees = Emp.search(
                    [("company_id", "=", company.id), ("hr_employee_folder_id", "!=", False)]
                )
                employees._generate_employee_documents_subfolders()
        return outcome


class HubHrConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    documents_employee_folder_id = of.Many2one(
        related="company_id.documents_employee_folder_id",
        readonly=False,
        string="Employees Folder",
    )
    employee_subfolders = of.Char(
        related="company_id.employee_subfolders",
        readonly=False,
        string="Employees Subfolders",
    )
    documents_hr_contracts_tags = of.Many2many(
        related="company_id.documents_hr_contracts_tags",
        readonly=False,
        string="Contracts",
    )
    documents_hr_group_id = of.Many2one(
        related="company_id.documents_hr_group_id",
        readonly=False,
        string="HR Access Group",
    )
