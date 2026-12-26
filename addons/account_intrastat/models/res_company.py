# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields as odoo_fields
from odoo import models


class ResCompany(models.Model):
    _inherit = "res.company"

    intrastat_region_id = odoo_fields.Many2one(
        "account.intrastat.code",
        "Intrastat Region",
        domain=[("type", "=", "region")],
    )
    intrastat_default_invoice_transaction_code_id = odoo_fields.Many2one(
        "account.intrastat.code",
        "Default Invoice Transaction Code",
        domain=[("type", "=", "transaction")],
    )
    intrastat_default_refund_transaction_code_id = odoo_fields.Many2one(
        "account.intrastat.code",
        "Default Refund Transaction Code",
        domain=[("type", "=", "transaction")],
    )
    intrastat_default_transport_mode_id = odoo_fields.Many2one(
        "account.intrastat.code",
        "Default Intrastat Transport Mode",
        domain=[("type", "=", "transport")],
    )
