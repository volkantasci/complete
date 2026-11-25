# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The cost reflection rules (7/A) of a company: which cost group goes through which reflection
account to which account at the year end."""
from odoo import api, fields, models
from odoo.exceptions import ValidationError

# (sequence, name, cost prefixes, reflection prefix, target prefix): the MSUGT's usual targets
# and the uniform chart's Turkish name of each group
TR_DEFAULT_REFLECTIONS = (
    (10, 'Direct raw materials and supplies', '71', '711', '151',
     'Direkt İlk Madde ve Malzeme Giderleri'),
    (20, 'Direct labour', '72', '721', '151', 'Direkt İşçilik Giderleri'),
    (30, 'General production expenses', '73', '731', '151', 'Genel Üretim Giderleri'),
    (40, 'Cost of production of services', '74', '741', '622', 'Hizmet Üretim Maliyeti'),
    (50, 'Research and development expenses', '75', '751', '630',
     'Araştırma ve Geliştirme Giderleri'),
    (60, 'Marketing, sales and distribution expenses', '76', '761', '631',
     'Pazarlama, Satış ve Dağıtım Giderleri'),
    (70, 'General administrative expenses', '77,702', '771', '632', 'Genel Yönetim Giderleri'),
    (80, 'Financial expenses', '78', '781', '660', 'Finansman Giderleri'),
    (90, 'Cost accounting connection (separate cost ledger)', '700', '701', '',
     'Maliyet Muhasebesi Bağlantı Hesapları'),
)


def split_prefixes(text):
    return [part.strip() for part in (text or '').split(',') if part.strip()]


class CompleteTrReflectionRule(models.Model):
    _name = 'complete.tr.reflection.rule'
    _description = 'Cost reflection rule (7/A)'
    _order = 'company_id, sequence, id'
    _check_company_auto = True

    sequence = fields.Integer(default=10)
    name = fields.Char(string='Cost group', required=True, translate=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        'res.company', required=True, index=True, default=lambda self: self.env.company,
        ondelete='cascade')
    cost_prefixes = fields.Char(
        string='Cost accounts', required=True,
        help='Code prefixes of the cost accounts closed through the reflection account, '
             'separated by commas (for example 77,702). Accounts that begin with the reflection '
             'prefix are left out.')
    reflection_prefix = fields.Char(
        string='Reflection account', required=True,
        help='Code prefix of the reflection account (for example 771).')
    target_prefix = fields.Char(
        string='Reflected to',
        help='Code prefix of the account that receives the costs (for example 632). Empty when '
             'the cost and reflection accounts must net to zero (700 and 701).')

    @api.constrains('cost_prefixes', 'reflection_prefix', 'target_prefix')
    def _tr_check_prefixes(self):
        for rule in self:
            for prefix in split_prefixes(rule.cost_prefixes) + [rule.reflection_prefix or '']:
                if not prefix.isdigit() or not prefix.startswith('7'):
                    raise ValidationError(self.env._(
                        'The cost and reflection prefixes of "%(rule)s" must be digits of '
                        'class 7, not "%(prefix)s".', rule=rule.name, prefix=prefix))
            target = (rule.target_prefix or '').strip()
            if target and (not target.isdigit() or target.startswith('7')):
                raise ValidationError(self.env._(
                    'The target of "%(rule)s" must be an account outside class 7, '
                    'not "%(target)s".',
                    rule=rule.name, target=target))

    @api.model
    def _tr_fill_defaults(self, companies):
        """Create the default rules for the companies that have none (archived ones count)."""
        rules = self.browse()
        for company in companies:
            if self.with_context(active_test=False).search_count(
                    [('company_id', '=', company.id)], limit=1):
                continue
            created = self.with_context(lang='en_US').create([{
                'sequence': sequence, 'name': name, 'company_id': company.id,
                'cost_prefixes': costs, 'reflection_prefix': reflection,
                'target_prefix': target or False,
            } for sequence, name, costs, reflection, target, _tr in TR_DEFAULT_REFLECTIONS])
            if self.env['res.lang']._lang_get('tr_TR'):
                for rule, row in zip(created, TR_DEFAULT_REFLECTIONS, strict=True):
                    rule.update_field_translations('name', {'tr_TR': row[5]})
            rules |= created
        return rules

    def action_tr_load_defaults(self):
        """Button of the list: the default rules of the current company when it has none."""
        self._tr_fill_defaults(self.env.company)
        return {'type': 'ir.actions.client', 'tag': 'reload'}


class AccountChartTemplate(models.AbstractModel):
    _inherit = 'account.chart.template'

    def _post_load_data(self, template_code, company, template_data):
        result = super()._post_load_data(template_code, company, template_data)
        if template_code == 'tr':
            self.env['complete.tr.reflection.rule']._tr_fill_defaults(company or self.env.company)
        return result
