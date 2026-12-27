# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models  #


class HrPayslipAttachmentPayment(models.Model):  #
    _name = "hr.payslip.attachment.payment"  #
    _description = "Payslip Adjustment Payment"  #
    _order = "id"  #

    attachment_id = fields.Many2one(  #
        "hr.salary.attachment", required=True, ondelete="cascade", index=True  #
    )
    payslip_id = fields.Many2one(  #
        "hr.payslip", required=True, ondelete="cascade", index=True  #
    )
    employee_id = fields.Many2one(  #
        related="payslip_id.employee_id", store=True, index=True  #
    )
    company_id = fields.Many2one(  #
        related="payslip_id.company_id", store=True, index=True  #
    )
    amount = fields.Float(required=True, digits="Payroll Rate")  #
    currency_id = fields.Many2one(  #
        related="payslip_id.currency_id", store=True  #
    )
