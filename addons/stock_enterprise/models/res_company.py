# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models  # stock-ent


class ResCompany(models.Model):  # stock-ent
    _inherit = "res.company"

    stock_confirmation_type = fields.Selection(  # stock-ent
        selection_add=[("whatsapp", "Whatsapp")],  # stock-ent
        ondelete={"whatsapp": "set default"},  # stock-ent
    )
