# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class HrPayrollStructureJournal(models.Model):
    _inherit = (
        'hr.payroll.structure'
    )

    journal_id = (
        fields.Many2one(
            comodel_name="account.journal",
            string="Salary Journal",
            company_dependent=True,
            domain=(
                "[('type', '=', 'general'), "
                "('company_id', 'in', allowed_company_ids)]"
            ),
            help="Journal receiving the entries for payslips computed "
            "with this pay structure.",
        )
    )
