# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class EsgEsrs(models.Model):
    _name = "esg.esrs"
    _description = "ESRS Disclosure Requirement"
    _order = "category, code, id"
    _rec_name = "complete_name"

    code = fields.Char(string="Code", required=True)
    name = fields.Char(string="Name", required=True, translate=True)
    complete_name = fields.Char(string="Full Name", compute="_compute_complete_name", store=True)
    section = fields.Char(string="Section")
    dr = fields.Char(string="Disclosure Requirement")
    category = fields.Selection(
        selection=[
            ("1_environment", "Environment"),
            ("2_social", "Social"),
            ("3_governance", "Governance"),
        ],
        string="Category",
        required=True,
    )

    _code_unique = models.Constraint("unique(code)", "The ESRS code must be unique.")

    @api.depends("code", "name")
    def _compute_complete_name(self):
        for esrs in self:
            esrs.complete_name = f"{esrs.code} - {esrs.name}" if esrs.code else esrs.name


class EsgNace(models.Model):
    _name = "esg.nace"
    _description = "NACE Economic Activity"
    _order = "code, id"
    _rec_name = "complete_name"

    code = fields.Char(string="Code", required=True)
    name = fields.Char(string="Activity", required=True, translate=True)
    complete_name = fields.Char(string="Full Name", compute="_compute_complete_name", store=True)

    _code_unique = models.Constraint("unique(code)", "The NACE code must be unique.")

    @api.depends("code", "name")
    def _compute_complete_name(self):
        for nace in self:
            nace.complete_name = f"{nace.code} {nace.name}" if nace.code else nace.name


class EsgTag(models.Model):
    _name = "esg.tag"
    _description = "ESG Tag"
    _order = "name, id"

    name = fields.Char(string="Tag", required=True, translate=True)
    color = fields.Integer(string="Color Index", default=0)

    _name_unique = models.Constraint("unique(name)", "The ESG tag name must be unique.")
