# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models
from odoo import fields as of

_IMPORT_WIZ_MODEL = "documents.import.to.spreadsheet"
_DOC_MODEL = "documents.document"
_SEP_LOOKUP = {
    "auto_detect": "",
    "comma": ",",
    "semicolon": ";",
    "tab": "\t",
}


class DocumentSpreadsheetImportWizard(models.TransientModel):
    _name = _IMPORT_WIZ_MODEL
    _description = "Convert Document to Spreadsheet"

    document_id = of.Many2one(_DOC_MODEL, string="Source File", required=True, ondelete="cascade")
    archive_document = of.Boolean(string="Move source file to trash", default=True)
    is_csv = of.Boolean(compute="_compute_is_csv_source", string="CSV Source")
    csv_separator_type = of.Selection(
        selection=[
            ("auto_detect", "Detect automatically"),
            ("comma", "Comma"),
            ("semicolon", "Semicolon"),
            ("tab", "Tab"),
            ("custom", "Custom"),
        ],
        string="Separator",
        default="auto_detect",
        required=True,
    )
    csv_separator = of.Char(
        string="Custom Separator",
        size=1,
        compute="_compute_csv_separator",
        store=True,
        readonly=False,
    )

    @api.depends("document_id", "document_id.mimetype", "document_id.name")
    def _compute_is_csv_source(self) -> None:
        for wiz in self:
            doc = wiz.document_id
            mime = (doc.mimetype or "").lower() if doc else ""
            fname = (doc.name or "").lower() if doc else ""
            wiz.is_csv = mime == "text/csv" or fname.endswith(".csv")

    @api.depends("csv_separator_type")
    def _compute_csv_separator(self) -> None:
        for wiz in self:
            if wiz.csv_separator_type in _SEP_LOOKUP:
                wiz.csv_separator = _SEP_LOOKUP[wiz.csv_separator_type] or False
            elif not wiz.csv_separator:
                wiz.csv_separator = ","

    def import_to_spreadsheet(self) -> dict:
        self.ensure_one()
        sep = (
            self.csv_separator if self.is_csv and self.csv_separator_type != "auto_detect" else None
        )
        converted = self.document_id._import_to_spreadsheet(
            csv_separator=sep,
            archive_source=bool(self.archive_document),
        )
        return converted.action_open_spreadsheet()
