# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import ast

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class AccountReportHorizontalGroup(models.Model):
    _name = "account.report.horizontal.group"
    _description = "Accounting Report Horizontal Group"
    _order = "id asc"

    _name_uniq = models.Constraint(
        "UNIQUE(name)",
        "A horizontal group with this name already exists.",
    )

    name = fields.Char(
        string="Name",
        required=True,
        translate=True,
    )
    rule_ids = fields.One2many(
        comodel_name="account.report.horizontal.group.rule",
        inverse_name="horizontal_group_id",
        string="Rules",
        required=True,
        copy=True,
    )
    report_ids = fields.Many2many(
        comodel_name="account.report",
        relation="account_report_horizontal_group_rel",
        column1="horizontal_group_id",
        column2="report_id",
        string="Reports",
    )

    def _get_header_levels_data(self):
        """Return ordered list of (field_name, matching_recordset) tuples for each rule."""
        self.ensure_one()
        levels = []
        aml_fields = self.env["account.move.line"]._fields
        active_companies = self.env.companies
        for rule in self.rule_ids:
            field_obj = aml_fields.get(rule.field_name)
            if not field_obj or not getattr(field_obj, "comodel_name", None):
                continue
            target_model = self.env[field_obj.comodel_name]
            try:
                domain = ast.literal_eval(rule.domain or "[]")
            except (ValueError, SyntaxError):
                domain = []
            if not isinstance(domain, list):
                domain = []
            if rule.field_name == "company_id":
                domain = [*domain, ("id", "in", active_companies.ids)]
                records = target_model.search(domain, order="name asc, id asc")
            elif rule.field_name == "journal_group_id":
                if "company_id" in target_model._fields:
                    domain = [
                        *domain,
                        "|",
                        ("company_id", "=", False),
                        ("company_id", "in", active_companies.ids),
                    ]
                records = target_model.search(
                    domain,
                    order="sequence asc, id asc"
                    if "sequence" in target_model._fields
                    else "id asc",
                )
            else:
                records = target_model.search(domain, order="id asc")
            levels.append((rule.field_name, records))
        return levels


class AccountReportHorizontalGroupRule(models.Model):
    _name = "account.report.horizontal.group.rule"
    _description = "Accounting Report Horizontal Group Rule"
    _order = "id asc"

    horizontal_group_id = fields.Many2one(
        comodel_name="account.report.horizontal.group",
        string="Horizontal Group",
        required=True,
        index=True,
        ondelete="cascade",
    )
    field_name = fields.Selection(
        selection="_selection_field_name",
        string="Field",
        required=True,
    )
    domain = fields.Char(
        string="Domain",
        required=True,
        default="[]",
    )
    res_model_name = fields.Char(
        string="Model",
        compute="_compute_res_model_name",
    )

    @api.model
    def _selection_field_name(self):
        aml = self.env["account.move.line"]
        choices = []
        for fname, field_obj in sorted(aml._fields.items()):
            if (
                field_obj.type in ("many2one", "many2many")
                and (
                    field_obj.store
                    or getattr(field_obj, "search", None)
                    or getattr(field_obj, "related", None)
                )
                and field_obj.comodel_name
            ):
                label = field_obj.string or fname
                choices.append((fname, label))
        return choices

    @api.depends("field_name")
    def _compute_res_model_name(self):
        aml_fields = self.env["account.move.line"]._fields
        for rule in self:
            field_obj = aml_fields.get(rule.field_name)
            rule.res_model_name = field_obj.comodel_name if field_obj else False

    @api.constrains("domain")
    def _check_domain_syntax(self):
        for rule in self:
            try:
                parsed = ast.literal_eval(rule.domain or "[]")
            except (ValueError, SyntaxError) as exc:
                raise ValidationError(
                    _("Invalid domain expression '%(dom)s': %(err)s", dom=rule.domain, err=exc)
                ) from exc
            if not isinstance(parsed, list):
                raise ValidationError(_("Horizontal group rule domain must be a list."))
