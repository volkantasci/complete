# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json

from odoo import api, fields, models

WORKBOOK_MODEL = "account.working.file.sheet"
WORKBOOK_ACTION_TAG = "action_open_working_file_sheet"
ACCOUNTANT_GROUP = "account.group_account_user"


class AuditWorkbookSheet(models.Model):
    _name = WORKBOOK_MODEL
    _description = "Audit Working File Spreadsheet"
    _inherit = ["spreadsheet.mixin"]
    _order = "id desc"

    name = fields.Char("Name", required=True, default="Working File Workbook")
    return_id = fields.One2many(
        "account.return", "working_file_sheet_id", "Working File", readonly=True
    )

    @api.model
    def _default_workbook_payload(self, title: str) -> str:
        doc = {
            "version": 18,
            "sheets": [
                {
                    "id": "sheet_summary",
                    "name": (title or "Summary")[:31],
                    "colNumber": 12,
                    "rowNumber": 50,
                    "cells": {"A1": {"content": title or "Audit Working File"}},
                }
            ],
            "entities": {},
            "styles": {},
            "formats": {},
            "borders": {},
        }
        return json.dumps(doc)

    @api.model
    def _create_spreadsheet(self, name: str | None = None, vals: dict | None = None):
        label = name or self.env._("Working File Workbook")
        if hasattr(self, "_empty_spreadsheet_data_base64"):
            data = {"name": label, "spreadsheet_binary_data": self._empty_spreadsheet_data_base64()}
        elif hasattr(self, "_empty_spreadsheet_data"):
            data = {"name": label, "spreadsheet_data": json.dumps(self._empty_spreadsheet_data())}
        else:
            data = {"name": label, "spreadsheet_data": self._default_workbook_payload(label)}
        if vals:
            data.update(vals)
        return self.create(data)

    def action_open_spreadsheet(self) -> dict:
        sheet = self.ensure_one() or self
        return {
            "type": "ir.actions.client",
            "tag": "action_open_working_file_sheet",
            "name": sheet.name,
            "params": {"spreadsheet_id": sheet.id},
        }

    @api.model
    def action_open_new_spreadsheet(self, name: str | None = None) -> dict:
        return self._create_spreadsheet(name=name).action_open_spreadsheet()

    def _get_spreadsheet_selector(self) -> dict:
        return {
            "model": self._name,
            "display_name": self.env._("Working File Spreadsheets"),
            "sequence": 45,
            "allow_create": self.env.user.has_group("account.group_account_user"),
        }


class AccountReturnSpreadsheet(models.Model):
    _inherit = "account.return"

    _uniq_working_file_sheet = models.Constraint(
        "UNIQUE(working_file_sheet_id)",
        "Each working file spreadsheet can only belong to one audit working file.",
    )

    working_file_sheet_id = fields.Many2one(
        comodel_name=WORKBOOK_MODEL,
        string="Workbook",
        ondelete="set null",
        copy=False,
    )

    def action_open_working_file_sheet(self) -> dict:
        rec = self[:1]
        if not rec:
            rec_id = self.env.context.get("active_audit_id") or self.env.context.get("active_id")
            rec = self.browse(int(rec_id)).exists() if rec_id else self.browse()
        if not rec:
            return self.env["account.working.file.sheet"].action_open_new_spreadsheet()
        if not rec.working_file_sheet_id:
            sheet = self.env["account.working.file.sheet"]._create_spreadsheet(
                name=self.env._("%s - Workbook", rec.name)
            )
            rec.working_file_sheet_id = sheet
        return rec.working_file_sheet_id.action_open_spreadsheet()


class IrHttpSpreadsheetFlag(models.AbstractModel):
    _inherit = "ir.http"

    def session_info(self) -> dict:
        info = super().session_info()
        if not info.get("can_insert_in_spreadsheet"):
            current_user = self.env.user
            allowed = bool(
                current_user
                and not current_user._is_public()
                and current_user.has_group(ACCOUNTANT_GROUP)
            )
            info["can_insert_in_spreadsheet"] = allowed
        return info
