# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, models
from odoo import fields as of
from odoo.exceptions import UserError

_DOC_MODEL = "documents.document"


class HubAccountReport(models.Model):
    _inherit = "account.report"

    def _init_options_buttons(self, options: dict) -> None:
        super()._init_options_buttons(options)
        cog_items = list(options.get("cog_buttons") or [])
        if self.env.user.has_group("account.group_account_user"):
            cog_items.append(
                {
                    "name": self.env._("Copy to Documents"),
                    "sequence": 30,
                    "action": "open_report_export_wizard",
                }
            )
        options["cog_buttons"] = sorted(cog_items, key=lambda item: item.get("sequence", 50))

    def open_report_export_wizard(self, options: dict) -> dict:
        self.ensure_one()
        default_folder = self.env.company.account_folder_id or self.env.ref(
            "documents.document_finance_folder", raise_if_not_found=False
        )
        fmt_model = self.env["account_reports.export.wizard.format"]
        wizard = self.env["account_reports.export.wizard"].create(
            {
                "doc_name": self.name,
                "report_model": self._name,
                "report_id": self.id,
                "report_options": options or self.get_options(),
                "folder_id": default_folder.id if default_folder else False,
            }
        )
        pdf_fmt = fmt_model.create(
            {"name": "PDF", "fun_to_call": "export_to_pdf", "export_wizard_id": wizard.id}
        )
        xlsx_fmt = fmt_model.create(
            {"name": "XLSX", "fun_to_call": "export_to_xlsx", "export_wizard_id": wizard.id}
        )
        wizard.write({"export_format_ids": [Command.set([pdf_fmt.id, xlsx_fmt.id])]})
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Export"),
            "res_model": "account_reports.export.wizard",
            "res_id": wizard.id,
            "view_mode": "form",
            "views": [
                (self.env.ref("account_reports.view_account_reports_export_wizard_form").id, "form")
            ],
            "target": "new",
            "context": {
                **dict(self.env.context),
                "export_wizard_available_format_ids": [pdf_fmt.id, xlsx_fmt.id],
            },
        }


class HubAccountReportExportWizard(models.TransientModel):
    _inherit = "account_reports.export.wizard"

    folder_id = of.Many2one(
        comodel_name=_DOC_MODEL,
        string="Folder",
        required=True,
        domain=[("shortcut_document_id", "=", False), ("type", "=", "folder")],
        default=lambda self: (
            self.env.company.account_folder_id
            or self.env.ref("documents.document_finance_folder", raise_if_not_found=False)
        ),
        help="Destination workspace folder where the generated report files will be stored.",
    )
    tag_ids = of.Many2many(
        comodel_name="documents.tag",
        relation="export_wiz_document_tag_rel",
        column1="wizard_id",
        column2="tag_id",
        string="Tags",
    )

    def export_report(self) -> dict:
        self.ensure_one()
        if not self.folder_id:
            parent_result = super().export_report()
            return parent_result
        if not self.export_format_ids:
            raise UserError(self.env._("Select at least one format to export into Documents."))
        payloads = self._get_attachments_to_save()
        Attachment = self.env["ir.attachment"].with_context(no_document=True)
        Document = self.env[_DOC_MODEL].with_context(no_document=True)
        created_docs = Document
        for item in payloads:
            folder_id = item.pop("folder_id", self.folder_id.id)
            tag_ids = item.pop("tag_ids", self.tag_ids.ids)
            att = Attachment.create(item)
            created_docs |= Document.create(
                {
                    "name": att.name,
                    "type": "binary",
                    "attachment_id": att.id,
                    "folder_id": folder_id,
                    "company_id": self.env.company.id,
                    "tag_ids": [Command.set(tag_ids)],
                }
            )
        domain = [("folder_id", "=", self.folder_id.id)]
        if self.tag_ids:
            domain.append(("tag_ids", "in", self.tag_ids.ids))
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Documents"),
            "res_model": _DOC_MODEL,
            "view_mode": "kanban,list,activity",
            "views": [(False, "kanban"), (False, "list"), (False, "activity")],
            "domain": domain,
            "context": {
                "searchpanel_default_user_folder_id": self.folder_id.id,
                "searchpanel_default_tag_ids": self.tag_ids.ids,
                "default_folder_id": self.folder_id.id,
            },
        }


class HubAccountReportExportFormat(models.TransientModel):
    _inherit = "account_reports.export.wizard.format"

    def get_attachment_vals(self, report, options: dict) -> dict:
        vals = super().get_attachment_vals(report, options)
        wizard = self.export_wizard_id
        if wizard.folder_id:
            vals["folder_id"] = wizard.folder_id.id
        if wizard.tag_ids:
            vals["tag_ids"] = wizard.tag_ids.ids
        return vals
