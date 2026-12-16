# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class HrJob(models.Model):
    _inherit = "hr.job"

    contract_template_id = fields.Many2one(
        "hr.version",
        string="Contract Template",
        domain=[("employee_id", "=", False)],
        check_company=True,
    )
