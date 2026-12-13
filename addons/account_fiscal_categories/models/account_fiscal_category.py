# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class CompleteFiscalCategory(models.Model):
    _name = 'account.fiscal.category'
    _description = 'Account Fiscal Category'
    _order = 'code, name'

    name = fields.Char(
        required=True,
        string='Category Name',
        translate=True,
    )
    code = fields.Char(
        required=True,
        string='Code',
    )
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        default=lambda self: self.env.company,
    )
    account_ids = fields.One2many(
        comodel_name='account.account',
        inverse_name='fiscal_category_id',
        string='Accounts',
        check_company=True,
    )

    _unique_code = models.Constraint(
        'unique(code)',
        'Fiscal category code must be unique.',
    )

    @api.model_create_multi
    def create(self, vals_list: list[dict]) -> "CompleteFiscalCategory":
        records = super().create(vals_list)
        for rec in records:
            rec._compute_display_name()
        return records

    def _compute_display_name(self) -> None:
        for rec in self:
            rec.display_name = f'{rec.code} - {rec.name}'

    def _search_display_name(
            self, operator: str, value: str) -> list:
        """Prefix search on code OR pattern search on name."""
        op = operator.lstrip('=')
        if op in ('ilike', 'not ilike'):
            raw = value.strip('%')
            neg = op == 'not ilike'
            return ['|', ('code', 'not ilike' if neg else 'ilike', raw + '%'),
                    ('name', 'not ilike' if neg else 'ilike', '%' + raw + '%')]
        if op in ('like', 'not like'):
            raw = value.strip('%')
            neg = op == 'not like'
            return ['|', ('code', 'not like' if neg else 'like', raw + '%'),
                    ('name', 'not like' if neg else 'like', raw)]
        return ['|', ('code', operator, value), ('name', operator, value)]


class CompleteAccountFiscalRate(models.Model):
    _name = 'account.account.fiscal.rate'
    _description = 'Account Fiscal Rate'
    _order = 'date_from desc, id desc'

    rate = fields.Float(
        required=True,
        string='Fiscal Rate (%)',
    )
    date_from = fields.Date(
        required=True,
        string='Start Date',
    )
    related_account_id = fields.Many2one(
        comodel_name='account.account',
        required=True,
        string='Account',
        index=True,
        ondelete='cascade',
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        required=True,
        string='Company',
        default=lambda self: self.env.company,
    )
