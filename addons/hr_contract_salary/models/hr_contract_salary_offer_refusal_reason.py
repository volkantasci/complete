# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class HrContractSalaryOfferRefusalReason(models.Model):
    _name = "hr.contract.salary.offer.refusal.reason"
    _description = "Salary Offer Refusal Reason"
    _order = "sequence, id"

    name = fields.Char(string="Reason", required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
