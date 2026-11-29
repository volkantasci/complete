# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json

from odoo import _, api, fields, models
from odoo.exceptions import UserError


def _col_letter(index):
    """Convert 0-based column index to A1 column name (0 -> A, 25 -> Z, 26 -> AA)."""
    result = []
    n = index + 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        result.append(chr(65 + rem))
    return "".join(reversed(result))


class CompleteSpreadsheetFolder(models.Model):
    _name = "complete.spreadsheet.folder"
    _description = "Spreadsheet Folder"
    _order = "sequence, name"

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    color = fields.Integer(default=0)
    spreadsheet_ids = fields.One2many("complete.spreadsheet", "folder_id", string="Spreadsheets")
    spreadsheet_count = fields.Integer(compute="_compute_spreadsheet_count")

    @api.depends("spreadsheet_ids")
    def _compute_spreadsheet_count(self):
        for folder in self:
            folder.spreadsheet_count = len(folder.spreadsheet_ids)


class CompleteSpreadsheet(models.Model):
    _name = "complete.spreadsheet"
    _description = "Complete Spreadsheet Workbook"
    _inherit = ["spreadsheet.mixin", "mail.thread", "mail.activity.mixin"]
    _order = "write_date desc, id desc"

    name = fields.Char(required=True, default="Untitled Spreadsheet", tracking=True)
    folder_id = fields.Many2one("complete.spreadsheet.folder", string="Folder", tracking=True)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
        index=True,
    )
    owner_id = fields.Many2one(
        "res.users",
        string="Owner",
        default=lambda self: self.env.user,
        tracking=True,
    )
    description = fields.Text()
    is_template = fields.Boolean(string="Template", default=False)
    active = fields.Boolean(default=True)
    revision_count = fields.Integer(string="Revision", default=1, readonly=True)
    dashboard_id = fields.Many2one(
        "spreadsheet.dashboard",
        string="Published Dashboard",
        readonly=True,
        copy=False,
    )

    def action_open_editor(self):
        self.ensure_one()
        return {
            "type": "ir.actions.client",
            "tag": "complete_spreadsheet_editor",
            "name": self.name,
            "params": {
                "spreadsheet_id": self.id,
            },
        }

    def get_editor_payload(self):
        """Return serialized workbook snapshot and Odoo locale/currency context for the editor."""
        self.ensure_one()
        self.check_access("read")
        raw = self.spreadsheet_data or json.dumps(self._empty_spreadsheet_data())
        snapshot = json.loads(raw)
        user_locale = self.env["res.lang"]._get_user_spreadsheet_locale()
        snapshot.setdefault("settings", {})["locale"] = user_locale
        default_currency = self.env["res.currency"].get_company_currency_for_spreadsheet()
        return {
            "id": self.id,
            "name": self.name,
            "revision_count": self.revision_count,
            "snapshot": snapshot,
            "default_currency": default_currency,
            "dashboard_id": self.dashboard_id.id,
        }

    def save_editor_snapshot(self, snapshot, name=None):
        """Persist updated o-spreadsheet JSON snapshot and bump revision counter."""
        self.ensure_one()
        self.check_access("write")
        if not isinstance(snapshot, dict):
            raise UserError(_("Spreadsheet payload must be a JSON object."))
        vals = {
            "spreadsheet_data": json.dumps(snapshot),
            "revision_count": self.revision_count + 1,
        }
        if name and isinstance(name, str) and name.strip():
            vals["name"] = name.strip()
        self.write(vals)
        return {
            "id": self.id,
            "name": self.name,
            "revision_count": self.revision_count,
        }

    def action_create_from_template(self):
        self.ensure_one()
        copy_rec = self.copy({
            "name": _("%s (Copy)", self.name),
            "is_template": False,
            "owner_id": self.env.user.id,
            "revision_count": 1,
        })
        return copy_rec.action_open_editor()

    def action_publish_to_dashboard(self, group_id=None):
        """Publish or update this workbook inside Odoo's native Spreadsheets Dashboard app."""
        self.ensure_one()
        DashboardGroup = self.env["spreadsheet.dashboard.group"]
        Dashboard = self.env["spreadsheet.dashboard"]

        if group_id:
            group = DashboardGroup.browse(group_id).exists()
        else:
            group = DashboardGroup.search([("name", "=", "Complete Spreadsheets")], limit=1)
            if not group:
                group = DashboardGroup.create({"name": "Complete Spreadsheets", "sequence": 50})

        if self.dashboard_id:
            self.dashboard_id.write({
                "name": self.name,
                "spreadsheet_data": self.spreadsheet_data,
            })
            dashboard = self.dashboard_id
        else:
            dashboard = Dashboard.create({
                "name": self.name,
                "dashboard_group_id": group.id,
                "spreadsheet_data": self.spreadsheet_data,
            })
            self.dashboard_id = dashboard.id

        return {
            "id": dashboard.id,
            "name": dashboard.name,
            "group_id": group.id,
        }

    def action_insert_model_snapshot(
        self, model_name, domain=None, field_names=None, sheet_name=None, limit=50
    ):
        """Populate a sheet with live records from an accessible Odoo model."""
        self.ensure_one()
        if model_name not in self.env:
            raise UserError(_("Model '%s' does not exist.", model_name))
        target = self.env[model_name]
        target.check_access("read")

        valid_fields = [f for f in (field_names or ["display_name"]) if f in target._fields]
        if not valid_fields:
            valid_fields = ["display_name"]

        records = target.search(domain or [], limit=max(1, min(int(limit or 50), 500)))
        snapshot = json.loads(self.spreadsheet_data or json.dumps(self._empty_spreadsheet_data()))
        sheets = snapshot.setdefault("sheets", [])
        if not sheets:
            sheets.append({
                "id": "sheet1",
                "name": "Sheet1",
                "colNumber": 26,
                "rowNumber": 100,
                "cells": {},
            })

        sheet = sheets[0]
        if sheet_name:
            sheet["name"] = sheet_name
        cells = sheet.setdefault("cells", {})

        for col_idx, fname in enumerate(valid_fields):
            ref = f"{_col_letter(col_idx)}1"
            cells[ref] = target._fields[fname].string or fname

        for row_idx, rec in enumerate(records, start=2):
            for col_idx, fname in enumerate(valid_fields):
                ref = f"{_col_letter(col_idx)}{row_idx}"
                val = rec[fname]
                if isinstance(val, models.BaseModel):
                    cells[ref] = ", ".join(val.mapped("display_name"))
                elif isinstance(val, bool):
                    cells[ref] = "TRUE" if val else "FALSE"
                elif val is None:
                    cells[ref] = ""
                else:
                    cells[ref] = str(val)

        if records:
            total_row = len(records) + 2
            cells[f"A{total_row}"] = f"=COUNTA(A2:A{total_row - 1})"

        self.save_editor_snapshot(snapshot)
        return len(records)
