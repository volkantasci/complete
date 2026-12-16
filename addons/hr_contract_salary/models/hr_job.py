# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields as odoo_fields
from odoo import models as odoo_models


class OfferJobBridge(odoo_models.Model):
    _inherit = "hr.job"

    contract_template_id = odoo_fields.Many2one(
        "hr.version",
        string='Contract Template',
        domain=[("employee_id", "=", False)],
        check_company=True,
    )
