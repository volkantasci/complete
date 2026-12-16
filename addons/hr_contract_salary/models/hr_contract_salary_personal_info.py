# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields as odoo_fields
from odoo import models as odoo_models

_DISPLAY_TYPES = [
    ("text", "Text"),
    ("radio", "Radio"),
    ("checkbox", "Checkbox"),
    ("date", "Date"),
    ("dropdown", "Dropdown"),
    ("integer", "Integer"),
    ("document", "Document"),
    ("email", "Email"),
]


class PersonalInfoSection(odoo_models.Model):
    _name = "hr.contract.salary.personal.info.type"
    _description = "Personal Info Section Type"
    _order = "sequence, id"

    name = odoo_fields.Char(
        string='Name', required=True, translate=True
    )
    sequence = odoo_fields.Integer(default=10)
    active = odoo_fields.Boolean(default=True)
    description = odoo_fields.Html(string='Description')
    info_ids = odoo_fields.One2many(
        "hr.contract.salary.personal.info",
        "type_id",
        string='Personal Info Fields',
    )


class PersonalInfoQuestion(odoo_models.Model):
    _name = "hr.contract.salary.personal.info"
    _description = "Salary Configurator Personal Info Field"
    _order = "sequence, id"

    name = odoo_fields.Char(
        string='Field Label', required=True, translate=True
    )
    sequence = odoo_fields.Integer(default=10)
    active = odoo_fields.Boolean(default=True)
    type_id = odoo_fields.Many2one(
        "hr.contract.salary.personal.info.type",
        string='Section',
    )
    applies_on = odoo_fields.Selection(
        selection=[
            ("employee", "Employee"),
            ("version_personal", "Employee Version"),
            ("bank_account", "Bank Account"),
        ],
        string='Applies On',
        required=True,
        default="employee",
    )
    res_field_id = odoo_fields.Many2one(
        "ir.model.fields",
        string='Linked Field',
        domain=[
            (
                "model",
                "in",
                ["hr.employee", "hr.version", "res.partner.bank"],
            )
        ],
    )
    display_type = odoo_fields.Selection(
        selection=_DISPLAY_TYPES,
        string='Display Type',
        required=True,
        default="text",
    )
    is_required = odoo_fields.Boolean(
        string='Required', default=False
    )
    impacts_net_salary = odoo_fields.Boolean(
        string='Impacts Net Salary', default=False
    )
    dropdown_selection = odoo_fields.Selection(
        selection=[
            ("specific", "Specific Values"),
            ("country", "Countries"),
            ("state", "States"),
            ("lang", "Languages"),
        ],
        string='Dropdown Source',
        default="specific",
    )
    parent_id = odoo_fields.Many2one(
        "hr.contract.salary.personal.info",
        string='Parent Field',
        index=True,
        ondelete="cascade",
    )
    child_ids = odoo_fields.One2many(
        "hr.contract.salary.personal.info",
        "parent_id",
        string='Conditional Fields',
    )
    value_ids = odoo_fields.One2many(
        "hr.contract.salary.personal.info.value",
        "personal_info_id",
        string='Specific Values',
    )
    description = odoo_fields.Html(string='Helper Text')
    placeholder = odoo_fields.Char(string='Placeholder')
    default_value = odoo_fields.Char(string='Default Value')
    country_id = odoo_fields.Many2one("res.country", string='Country')


class PersonalInfoChoice(odoo_models.Model):
    _name = "hr.contract.salary.personal.info.value"
    _description = "Personal Info Dropdown Value"
    _order = "sequence, id"

    personal_info_id = odoo_fields.Many2one(
        "hr.contract.salary.personal.info",
        string='Personal Info Field',
        required=True,
        ondelete="cascade",
        index=True,
    )
    name = odoo_fields.Char(
        string='Label', required=True, translate=True
    )
    value = odoo_fields.Char(string='Value', required=True)
    sequence = odoo_fields.Integer(default=10)
    active = odoo_fields.Boolean(default=True)
