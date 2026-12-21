# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models
from odoo import fields as odoo_fields

SUPPLEMENTARY_UNITS = [
    ("c/k", "c/k"),
    ("ce/el", "ce/el"),
    ("ct/l", "ct/l"),
    ("g", "g"),
    ("gi F / S", "gi F / S"),
    ("kg H2O2", "kg H2O2"),
    ("kg K2O", "kg K2O"),
    ("kg KOH", "kg KOH"),
    ("kg met.am.", "kg met.am."),
    ("kg N", "kg N"),
    ("kg NaOH", "kg NaOH"),
    ("kg/net eda", "kg/net eda"),
    ("kg P2O5", "kg P2O5"),
    ("kg 90 % sdt", "kg 90 % sdt"),
    ("kg U", "kg U"),
    ("1 000 kWh", "1 000 kWh"),
    ("l", "l"),
    ("l alc. 100 %", "l alc. 100 %"),
    ("m", "m"),
    ("m2", "m2"),
    ("m3", "m3"),
    ("1 000 m3", "1 000 m3"),
    ("pa", "pa"),
    ("p/st", "p/st"),
    ("100 p/st", "100 p/st"),
    ("1 000 p/st", "1 000 p/st"),
    ("TJ", "TJ"),
    ("t. CO2", "t. CO2"),
]

CODE_TYPES = [
    ("commodity", "Commodity"),
    ("service", "Service"),
    ("transport", "Transport"),
    ("transaction", "Transaction"),
    ("region", "Region"),
]


class AccountIntrastatCode(
    models.Model,
):
    _name = "account.intrastat.code"
    _description = "Intrastat Code"
    _order = "type, code, id"
    _rec_names_search = ("code", "name", "description")
    _translate = False

    name = odoo_fields.Char("Name")
    code = odoo_fields.Char("Code", required=True)
    country_id = odoo_fields.Many2one(
        "res.country",
        "Country",
        domain=[("country_group_ids.code", "=", "INTRASTAT")],
    )
    description = odoo_fields.Char("Description")
    type = odoo_fields.Selection(CODE_TYPES, "Type", required=True, default="commodity")
    supplementary_unit = odoo_fields.Selection(SUPPLEMENTARY_UNITS, "Supplementary Unit")
    expiry_date = odoo_fields.Date("Expiry Date")
    start_date = odoo_fields.Date("Start Date")
    active = odoo_fields.Boolean("Active", default=True)

    _unique_code_type_country = models.Constraint(
        "UNIQUE (code, type, country_id)",
        "The combination of code, type and country must be unique.",
    )
    _unique_code_type_country_nulls = models.UniqueIndex(
        "(code, type, COALESCE(country_id, 0))",
        "The combination of code, type and country must be unique.",
    )

    @api.depends("code", "name", "description")
    def _compute_display_name(self):
        for record in self:
            label = record.name or record.description or ""
            record.display_name = f"{record.code or ''} {label}".strip()

    def _is_valid_today(self):
        self.ensure_one()
        today = odoo_fields.Date.context_today(self)
        return (
            self.active
            and (not self.start_date or self.start_date <= today)
            and (not self.expiry_date or today < self.expiry_date)
        )
