# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models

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


class HrContractSalaryBenefit(models.Model):
    _inherit = "hr.contract.salary.benefit"

    _fold_res_field_required = models.Constraint(
        "CHECK(NOT folded OR fold_res_field_id IS NOT NULL)",
        "A folded benefit must define the field used to collapse it.",
    )

    is_configurable_benefit = fields.Boolean(
        string="Configurable Benefit",
        default=False,
    )
    show_name = fields.Boolean(string="Show Name", default=True)
    folded = fields.Boolean(string="Folded", default=False)
    fold_label = fields.Char(string="Fold Label")
    fold_res_field_id = fields.Many2one(
        "ir.model.fields",
        string="Fold Field",
        domain=[("model", "in", ["hr.version", "hr.employee"])],
    )
    manual_res_field_id = fields.Many2one(
        "ir.model.fields",
        string="Manual Field",
        domain=[("model", "in", ["hr.version", "hr.employee"])],
    )
    benefit_ids = fields.Many2many(
        "hr.contract.salary.benefit",
        relation="hr_contract_salary_benefit_benefit_rel",
        column1="benefit_id",
        column2="child_benefit_id",
        string="Included Benefits",
    )
    icon = fields.Char(string="Icon")
    display_type = fields.Selection(
        selection=_DISPLAY_TYPES,
        string="Display Type",
        default="always",
        required=True,
    )
    slider_min = fields.Float(string="Slider Minimum", default=0.0)
    slider_max = fields.Float(string="Slider Maximum", default=100.0)
    slider_step = fields.Float(string="Slider Step", default=1.0)
    value_ids = fields.One2many(
        "hr.contract.salary.benefit.value",
        "benefit_id",
        string="Available Values",
    )
    value_type = fields.Selection(
        selection=[
            ("fixed", "Fixed"),
            ("version", "Employee Version"),
            ("sum", "Sum of Benefits"),
            ("monthly_total", "Monthly Total"),
            ("payslip", "Payslip Line"),
        ],
        string="Value Type",
        default="fixed",
    )
    always_show_description = fields.Boolean(
        string="Always Show Description",
        default=False,
    )
    requested_documents_field_ids = fields.Many2many(
        "ir.model.fields",
        relation="hr_contract_salary_benefit_document_field_rel",
        column1="benefit_id",
        column2="field_id",
        string="Requested Documents",
        domain=[("ttype", "=", "binary")],
    )
    uom = fields.Selection(
        selection=_UOM_TYPES,
        string="Unit of Measure",
        default="currency",
    )
    activity_type_id = fields.Many2one(
        "mail.activity.type",
        string="Follow-up Activity",
    )
    activity_creation = fields.Selection(
        selection=[
            ("none", "Do Not Create"),
            ("on_signed", "After Signing"),
            ("on_refused", "After Refusal"),
        ],
        string="Create Activity",
        default="none",
    )
    activity_creation_type = fields.Selection(
        selection=[
            ("fixed", "Fixed Responsible"),
            ("employee", "Employee's Manager"),
            ("responsible", "Document Responsible"),
        ],
        string="Activity Responsible Mode",
        default="fixed",
    )
    activity_responsible_id = fields.Many2one(
        "res.users",
        string="Activity Responsible",
    )
    sign_template_id = fields.Many2one(
        "sign.template",
        string="Follow-up Sign Template",
    )
    sign_copy_partner_id = fields.Many2one(
        "res.partner",
        string="Copy Partner",
    )
    sign_frenquency = fields.Selection(
        selection=[
            ("once", "Once"),
            ("yearly", "Every Year"),
        ],
        string="Signature Frequency",
        default="once",
    )


class HrContractSalaryBenefitValue(models.Model):
    _name = "hr.contract.salary.benefit.value"
    _description = "Salary Benefit Value"
    _order = "sequence, id"

    benefit_id = fields.Many2one(
        "hr.contract.salary.benefit",
        string="Benefit",
        required=True,
        ondelete="cascade",
        index=True,
    )
    name = fields.Char(string="Label", required=True, translate=True)
    sequence = fields.Integer(default=10)
    value = fields.Char(string="Value")
    description = fields.Html(string="Description")
    res_field_id = fields.Many2one(
        "ir.model.fields",
        string="Linked Field",
        domain=[("model", "in", ["hr.version", "hr.employee"])],
    )
    active = fields.Boolean(default=True)
