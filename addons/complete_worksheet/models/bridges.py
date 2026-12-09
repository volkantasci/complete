# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class FsmOrder(models.Model):
    _inherit = "fsm.order"

    worksheet_template_id = fields.Many2one(
        comodel_name="complete.worksheet.template",
        string="Worksheet Template",
        domain=[("target_domain", "in", ("fieldservice", "general"))],
    )
    worksheet_entry_ids = fields.One2many(
        comodel_name="complete.worksheet.entry",
        inverse_name="fsm_order_id",
        string="Worksheets",
    )
    worksheet_count = fields.Integer(compute="_compute_worksheet_count")

    @api.depends("worksheet_entry_ids")
    def _compute_worksheet_count(self):
        for rec in self:
            rec.worksheet_count = len(rec.worksheet_entry_ids)

    def action_open_worksheets(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Worksheets"),
            "res_model": "complete.worksheet.entry",
            "view_mode": "list,form",
            "domain": [("fsm_order_id", "=", self.id)],
            "context": {
                "default_fsm_order_id": self.id,
                "default_template_id": self.worksheet_template_id.id,
            },
        }


class MaintenanceRequest(models.Model):
    _inherit = "maintenance.request"

    complete_worksheet_template_id = fields.Many2one(
        comodel_name="complete.worksheet.template",
        string="Legacy Worksheet Template",
        domain=[("target_domain", "in", ("maintenance", "general"))],
    )
    worksheet_entry_ids = fields.One2many(
        comodel_name="complete.worksheet.entry",
        inverse_name="maintenance_request_id",
        string="Worksheets",
    )
    worksheet_count = fields.Integer(compute="_compute_worksheet_count")

    @api.depends("worksheet_entry_ids")
    def _compute_worksheet_count(self):
        for rec in self:
            rec.worksheet_count = len(rec.worksheet_entry_ids)

    def action_open_worksheets(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Worksheets"),
            "res_model": "complete.worksheet.entry",
            "view_mode": "list,form",
            "domain": [("maintenance_request_id", "=", self.id)],
            "context": {
                "default_maintenance_request_id": self.id,
                "default_template_id": self.complete_worksheet_template_id.id,
            },
        }


class QualityCheckWorksheet(models.Model):
    _inherit = "quality.check"

    complete_worksheet_template_id = fields.Many2one(
        comodel_name="complete.worksheet.template",
        string="Legacy Worksheet Template",
        domain=[("target_domain", "in", ("quality", "general"))],
    )
    worksheet_entry_ids = fields.One2many(
        comodel_name="complete.worksheet.entry",
        inverse_name="quality_check_id",
        string="Worksheets",
    )
    worksheet_count = fields.Integer(compute="_compute_worksheet_count")

    @api.depends("worksheet_entry_ids")
    def _compute_worksheet_count(self):
        for rec in self:
            rec.worksheet_count = len(rec.worksheet_entry_ids)

    def action_open_worksheets(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Worksheets"),
            "res_model": "complete.worksheet.entry",
            "view_mode": "list,form",
            "domain": [("quality_check_id", "=", self.id)],
            "context": {
                "default_quality_check_id": self.id,
                "default_template_id": self.complete_worksheet_template_id.id,
            },
        }
