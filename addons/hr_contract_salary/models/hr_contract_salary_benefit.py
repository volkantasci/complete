# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields as odoo_fields
from odoo import models as odoo_models

_DISPLAY_TYPES = [
    ("always", "Always Visible"),
    ("dropdown", "Dropdown"),
    ("dropdown-group", "Dropdown Group"),
    ("radio", "Radio Buttons"),
    ("slider", "Slider"),
    ("manual", "Manual Input"),
    ("text", "Text"),
]

_UOM_TYPES = [
    ("days", "Days"),
    ("percent", "Percent"),
    ("currency", "Currency"),
    ("length_metric_system", "Metric Length"),
]


class ConfigurableSalaryBenefit(odoo_models.Model):
    _inherit = "hr.contract.salary.benefit"

    _fold_res_field_required = odoo_models.Constraint(
        "CHECK(NOT folded OR fold_res_field_id IS NOT NULL)",
        "A folded benefit must define the field used to collapse it.",
    )

    is_configurable_benefit = odoo_fields.Boolean(
        string='Configurable Benefit',
        default=False,
    )
    show_name = odoo_fields.Boolean(string='Show Name', default=True)
    folded = odoo_fields.Boolean(string='Folded', default=False)
    fold_label = odoo_fields.Char(string='Fold Label')
    fold_res_field_id = odoo_fields.Many2one(
        "ir.model.fields",
        string='Fold Field',
        domain=[("model", "in", ["hr.version", "hr.employee"])],
    )
    manual_res_field_id = odoo_fields.Many2one(
        "ir.model.fields",
        string='Manual Field',
        domain=[("model", "in", ["hr.version", "hr.employee"])],
    )
    benefit_ids = odoo_fields.Many2many(
        "hr.contract.salary.benefit",
        relation="hr_contract_salary_benefit_benefit_rel",
        column1="benefit_id",
        column2="child_benefit_id",
        string='Included Benefits',
    )
    icon = odoo_fields.Char(string='Icon')
    display_type = odoo_fields.Selection(
        selection=_DISPLAY_TYPES,
        string='Display Type',
        default="always",
        required=True,
    )
    slider_min = odoo_fields.Float(
        string='Slider Minimum', default=0.0
    )
    slider_max = odoo_fields.Float(
        string='Slider Maximum', default=100.0
    )
    slider_step = odoo_fields.Float(string='Slider Step', default=1.0)
    value_ids = odoo_fields.One2many(
        "hr.contract.salary.benefit.value",
        "benefit_id",
        string='Available Values',
    )
    value_type = odoo_fields.Selection(
        selection=[
            ("fixed", "Fixed"),
            ("version", "Employee Version"),
            ("sum", "Sum of Benefits"),
            ("monthly_total", "Monthly Total"),
            ("payslip", "Payslip Line"),
        ],
        string='Value Type',
        default="fixed",
    )
    always_show_description = odoo_fields.Boolean(
        string='Always Show Description',
        default=False,
    )
    requested_documents_field_ids = odoo_fields.Many2many(
        "ir.model.fields",
        relation="hr_contract_salary_benefit_document_field_rel",
        column1="benefit_id",
        column2="field_id",
        string='Requested Documents',
        domain=[("ttype", "=", "binary")],
    )
    uom = odoo_fields.Selection(
        selection=_UOM_TYPES,
        string='Unit of Measure',
        default="currency",
    )
    activity_type_id = odoo_fields.Many2one(
        "mail.activity.type",
        string='Follow-up Activity',
    )
    activity_creation = odoo_fields.Selection(
        selection=[
            ("none", "Do Not Create"),
            ("on_signed", "After Signing"),
            ("on_refused", "After Refusal"),
        ],
        string='Create Activity',
        default="none",
    )
    activity_creation_type = odoo_fields.Selection(
        selection=[
            ("fixed", "Fixed Responsible"),
            ("employee", "Employee's Manager"),
            ("responsible", "Document Responsible"),
        ],
        string='Activity Responsible Mode',
        default="fixed",
    )
    activity_responsible_id = odoo_fields.Many2one(
        "res.users",
        string='Activity Responsible',
    )
    sign_template_id = odoo_fields.Many2one(
        "sign.template",
        string='Follow-up Sign Template',
    )
    sign_copy_partner_id = odoo_fields.Many2one(
        "res.partner",
        string='Copy Partner',
    )
    sign_frenquency = odoo_fields.Selection(
        selection=[
            ("once", "Once"),
            ("yearly", "Every Year"),
        ],
        string='Signature Frequency',
        default="once",
    )


class ConfigurableBenefitOption(odoo_models.Model):
    _name = "hr.contract.salary.benefit.value"
    _description = "Salary Benefit Value"
    _order = "sequence, id"

    benefit_id = odoo_fields.Many2one(
        "hr.contract.salary.benefit",
        string='Benefit',
        required=True,
        ondelete="cascade",
        index=True,
    )
    name = odoo_fields.Char(
        string='Label', required=True, translate=True
    )
    sequence = odoo_fields.Integer(default=10)
    value = odoo_fields.Char(string='Value')
    description = odoo_fields.Html(string='Description')
    res_field_id = odoo_fields.Many2one(
        "ir.model.fields",
        string='Linked Field',
        domain=[("model", "in", ["hr.version", "hr.employee"])],
    )
    active = odoo_fields.Boolean(default=True)
