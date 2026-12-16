# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields as odoo_fields
from odoo import models as odoo_models


class OfferDeclineReason(odoo_models.Model):
    _name = "hr.contract.salary.offer.refusal.reason"
    _description = "Salary Offer Refusal Reason"
    _order = "sequence, id"

    name = odoo_fields.Char(
        string='Reason', required=True, translate=True
    )
    sequence = odoo_fields.Integer(default=10)
    active = odoo_fields.Boolean(default=True)
