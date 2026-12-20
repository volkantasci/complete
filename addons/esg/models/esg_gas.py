# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

MANDATORY_GAS_CODES = frozenset(
    {
        "co2",
        "ch4",
        "ch4f",
        "ch4b",
        "n2o",
        "sf6",
        "nf3",
        "hfc_23",
        "hfc_32",
        "hfc_41",
        "hfc_123",
        "hfc_124",
        "hfc_125",
        "hfc_134a",
        "hfc_142b",
        "hfc_143a",
        "hfc_152a",
        "hfc_227ea",
        "hfc_236fa",
        "hfc_245fa",
        "hfc_365mfc",
        "hfc_4310mee",
        "pfc_14",
        "pfc_116",
        "pfc_218",
        "pfc_3_1_10",
        "pfc_4_1_12",
        "pfc_5_1_12",
        "pfc_6_1_14",
    }
)


class EsgGas(models.Model):
    _name = "esg.gas"
    _description = "Greenhouse Gas"
    _order = "sequence, id"
    _rec_name = "name"

    name = fields.Char(string="Gas", required=True, translate=True)
    sequence = fields.Integer(default=10)
    global_warming_potential = (fields.Integer(
        string="Global Warming Potential", required=True, aggregator="avg"
    ))
    category = fields.Selection(
        selection=[
            ("co2", "Carbon Dioxide"),
            ("ch4", "Methane"),
            ("n2o", "Nitrous Oxide"),
            ("hfc", "Hydrofluorocarbons"),
            ("pfc", "Perfluorocarbons"),
            ("sf6", "Sulphur Hexafluoride"),
            ("nf3", "Nitrogen Trifluoride"),
            ("other", "Other"),
        ],
        string="Family",
    )
    code = fields.Char(string="Code", required=True)
    is_mandatory_gas = fields.Boolean(string="Mandatory Gas", compute="_compute_is_mandatory_gas")

    _code_unique = models.Constraint("unique(code)", "The greenhouse gas code must be unique.")
    _gwp_non_zero = models.Constraint(
        "CHECK(global_warming_potential <> 0)",
        "The global warming potential must be different from zero.",
    )

    @api.depends("code")
    def _compute_is_mandatory_gas(self,):
        for gas in self:
            gas.is_mandatory_gas = (gas.code or "").lower() in MANDATORY_GAS_CODES

    @api.constrains("global_warming_potential")
    def _check_global_warming_potential(self):
        for gas in self:
            if not gas.global_warming_potential:
                raise ValidationError(
                    self.env._("The global warming potential must be different from zero.")
                )

    @api.ondelete(at_uninstall=False)
    def _unlink_except_mandatory_gas(self):
        mandatory = self.filtered(lambda gas: gas.is_mandatory_gas)
        if mandatory:
            raise UserError(
                self.env._(
                    "Mandatory greenhouse gases cannot be deleted: %s",
                    ", ".join(mandatory.mapped("name")),
                )
            )
