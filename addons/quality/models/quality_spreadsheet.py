# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import _, api, fields, models


class CompleteQualitySpreadsheetTemplate(models.Model):
    _name = "quality.spreadsheet.template"
    _description = "Quality Control Spreadsheet Template"
    _order = "name, id"

    name = fields.Char(string="Name", required=True)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        index=True,
        default=lambda self: self.env.company,
    )
    check_cell = fields.Char(string="Success Cell", default="A1")
    spreadsheet_data = fields.Text(string="Spreadsheet Payload")

    def action_open_spreadsheet(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.name,
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "current",
        }


class CompleteQualityCheckSpreadsheet(models.Model):
    _name = "quality.check.spreadsheet"
    _description = "Quality Inspection Spreadsheet Record"
    _order = "id desc"

    name = fields.Char(string="Name", required=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        index=True,
        default=lambda self: self.env.company,
    )
    template_id = fields.Many2one("quality.spreadsheet.template", string="Template")
    check_cell = fields.Char(string="Success Cell", default="A1")
    spreadsheet_data = fields.Text(string="Spreadsheet Payload")
    check_result = fields.Boolean(string="Cell Passed")

    def action_open_spreadsheet(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Quality Spreadsheet — %s", self.name),
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    @api.autovacuum
    def _gc_inactive_spreadsheets(self):
        cutoff = fields.Datetime.now() - timedelta(days=30)
        stale = self.search([("active", "=", False), ("write_date", "<", cutoff)])
        stale.unlink()
