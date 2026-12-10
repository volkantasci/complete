# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models
from odoo import fields as of
from odoo.exceptions import UserError, ValidationError

_DOC_MODEL = "documents.document"

_STATUS_TAG_SPECS = (
    ("documents_tag_draft", "Draft", 0),
    ("documents_tag_to_validate", "To validate", 3),
    ("documents_tag_validated", "Validated", 10),
    ("documents_tag_deprecated", "Deprecated", 1),
)


class HubProjectDocumentTag(models.Model):
    _inherit = "documents.tag"

    @api.model
    def _ensure_documents_project_tags_exist(self) -> None:
        """Create canonical project workflow status tags in documents namespace when absent."""
        IrModelData = self.env["ir.model.data"].sudo()
        for xml_name, label, color in _STATUS_TAG_SPECS:
            if self.env.ref(f"documents.{xml_name}", raise_if_not_found=False):
                continue
            tag = self.sudo().search([("name", "=", label)], limit=1)
            if not tag:
                tag = self.sudo().create({"name": label, "color": color})
            IrModelData.create(
                {
                    "module": "documents",
                    "name": xml_name,
                    "model": "documents.tag",
                    "res_id": tag.id,
                    "noupdate": True,
                }
            )


class HubProjectDocument(models.Model):
    _inherit = _DOC_MODEL

    project_ids = of.One2many(
        comodel_name="project.project",
        inverse_name="documents_folder_id",
        string="Linked Projects",
    )

    def _get_project_root_folder(self):
        return self.env.ref("documents_project.document_project_folder", raise_if_not_found=False)

    def _archive_except_project_folder(self) -> None:
        root = self._get_project_root_folder()
        if root and root.id in self.ids:
            raise UserError(self.env._("The shared Projects root folder cannot be archived."))

    @api.ondelete(at_uninstall=False)
    def unlink_except_project_folder(self) -> None:
        root = self._get_project_root_folder()
        if root and root.id in self.ids:
            raise UserError(self.env._("The shared Projects root folder cannot be deleted."))
        in_use = (
            self.env["project.project"]
            .sudo()
            .with_context(active_test=False)
            .search([("documents_folder_id", "in", self.ids)])
        )
        if in_use:
            names = ", ".join(in_use.mapped("display_name"))
            raise UserError(
                self.env._(
                    "Cannot delete a folder linked to existing project(s): %s.",
                    names,
                )
            )

    def _get_no_unlink_domain(self) -> list:
        parent_dom = super()._get_no_unlink_domain()
        root = self._get_project_root_folder()
        clauses = [("project_ids", "!=", False)]
        if root:
            clauses.append(("id", "=", root.id))
        combined = clauses[0]
        if len(clauses) == 2:
            return ["|", clauses[0], "|", clauses[1]] + list(parent_dom)
        return ["|", combined] + list(parent_dom)

    @api.constrains("company_id")
    def _check_company_fits_projects_and_settings(self) -> None:
        root = self._get_project_root_folder()
        for folder in self.sudo():
            if root and folder.id == root.id and folder.company_id:
                raise ValidationError(
                    self.env._(
                        "The shared Projects root folder must remain visible across all companies."
                    )
                )
            if not folder.company_id:
                continue
            bad_projects = folder.project_ids.filtered(
                lambda p, co=folder.company_id: p.company_id != co
            )
            if bad_projects:
                raise ValidationError(
                    self.env._(
                        "Folder '%(folder)s' conflicts with linked project(s): %(projects)s.",
                        folder=folder.name,
                        projects=", ".join(bad_projects.mapped("display_name")),
                    )
                )
            bad_companies = (
                self.env["res.company"]
                .sudo()
                .search(
                    [
                        ("documents_project_folder_id", "=", folder.id),
                        ("id", "!=", folder.company_id.id),
                    ]
                )
            )
            if bad_companies:
                raise ValidationError(
                    self.env._(
                        "Folder '%(folder)s' is the default project folder for: %(companies)s.",
                        folder=folder.name,
                        companies=", ".join(bad_companies.mapped("name")),
                    )
                )

    def _get_project_from_closest_ancestor(self) -> object:
        self.ensure_one()
        cursor = self if self.type == "folder" else self.folder_id
        visited = set()
        while cursor and cursor.id not in visited:
            visited.add(cursor.id)
            linked = cursor.sudo().project_ids.filtered("active")
            if len(linked) == 1:
                return linked
            if len(linked) > 1:
                return self.env["project.project"]
            cursor = cursor.folder_id
        return self.env["project.project"]

    def _get_link_to_project_values(self, folder) -> dict:
        if not folder:
            return {}
        project = folder._get_project_from_closest_ancestor()
        if project and project.partner_id:
            return {"partner_id": project.partner_id.id}
        return {}

    def write(self, vals):
        if (
            "active" in vals
            and not vals["active"]
            and not self.env.context.get("allow_project_root_archive")
        ):
            self._archive_except_project_folder()
        outcome = super().write(vals)
        if vals.get("folder_id") and "partner_id" not in vals:
            dest = self.sudo().browse(vals["folder_id"]).exists()
            extra = self._get_link_to_project_values(dest)
            if extra.get("partner_id"):
                targets = self.filtered(lambda d: d.type != "folder" and not d.partner_id)
                if targets:
                    super(HubProjectDocument, targets).write(extra)
        return outcome

    @api.model
    def _search_display_name(self, operator, value):
        base_dom = list(super()._search_display_name(operator, value))
        excluded_root = self.env.context.get("project_documents_template_folder")
        if excluded_root:
            base_dom.append(("id", "not child_of", int(excluded_root)))
        return base_dom


class HubProjectAttachment(models.Model):
    _inherit = "ir.attachment"

    def get_documents_operation_add_destination(self) -> int | str:
        self.ensure_one()
        if self.res_model == "project.project" and self.res_id:
            proj = self.env["project.project"].sudo().browse(self.res_id).exists()
            if proj and proj.documents_folder_id:
                return proj.documents_folder_id.id
        if self.res_model == "project.task" and self.res_id:
            task = self.env["project.task"].sudo().browse(self.res_id).exists()
            if task and task.project_id.documents_folder_id:
                return task.project_id.documents_folder_id.id
        fallback = super().get_documents_operation_add_destination()
        return fallback
