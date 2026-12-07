# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from odoo import fields, models


class CompleteAppraisalTemplate(models.Model):
    _name = "hr.appraisal.template"
    _description = "Appraisal Feedback Template"
    _rec_name = "description"
    _order = "sequence, description, id"

    description = fields.Char("Short Name", required=True, copy=True)
    company_id = fields.Many2one(
        "res.company", "Company", default=lambda self: self.env.company, index=True
    )
    sequence = fields.Integer("Sequence", default=10)
    department_ids = fields.Many2many(
        "hr.department",
        string="Departments",
        domain="[('company_id', 'in', [company_id, False])]",
    )
    appraisal_employee_feedback_template = fields.Html("Employee Feedback", translate=True)
    appraisal_manager_feedback_template = fields.Html("Manager Feedback", translate=True)

    def copy_data(self, default: dict | None = None) -> list[dict]:
        rows = super().copy_data(default)
        for rec, row in zip(self, rows, strict=False):
            if not default or "description" not in default:
                row["description"] = self.env._("%s (Copy)", rec.description)
        return rows
