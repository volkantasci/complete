# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, fields, models


def subscription_domain(env, projects, analytic_accounts):
    """Domain of subscriptions linked to projects/analytic accounts.

    A subscription is linked when its Project field is one of the projects,
    or when a line carries one of the analytic accounts in its analytic
    distribution. The analytic match is filtered in Python because
    ``analytic_distribution`` is a JSON map keyed by analytic account id.
    """
    if not projects and not analytic_accounts:
        return [('id', '=', 0)]
    order_ids = set()
    if projects:
        order_ids |= set(
            env['sale.order']
            .sudo()
            .search([('is_subscription', '=', True), ('project_id', 'in', projects.ids)])
            .ids
        )
    account_ids = set(analytic_accounts.ids) if analytic_accounts else set()
    if account_ids:
        for line in env['sale.order.line'].sudo().search([
            ('order_id.is_subscription', '=', True),
            ('analytic_distribution', '!=', False),
        ]):
            keys = {int(k) for k in (line.analytic_distribution or {}) if str(k).isdigit()}
            if keys & account_ids:
                order_ids.add(line.order_id.id)
    return [('id', 'in', sorted(order_ids))]


class AccountAnalyticAccount(models.Model):
    _inherit = 'account.analytic.account'

    subscription_count = fields.Integer(
        string='Subscriptions',
        compute='_compute_subscription_count',
    )

    def _compute_subscription_count(self):
        Project = self.env['project.project']
        for account in self:
            projects = Project.search([('account_id', '=', account.id)])
            account.subscription_count = self.env['sale.order'].search_count(
                subscription_domain(self.env, projects, account)
            )

    def action_view_subscriptions(self):
        self.ensure_one()
        projects = self.env['project.project'].search([('account_id', '=', self.id)])
        return {
            'type': 'ir.actions.act_window',
            'name': _('Subscriptions'),
            'res_model': 'sale.order',
            'view_mode': 'list,form',
            'domain': subscription_domain(self.env, projects, self),
            'context': {'from_analytic_account': self.id},
            'target': 'current',
        }


class ProjectProject(models.Model):
    _inherit = 'project.project'

    subscription_count = fields.Integer(
        string='Subscriptions',
        compute='_compute_subscription_count',
    )

    def _compute_subscription_count(self):
        for project in self:
            project.subscription_count = self.env['sale.order'].search_count(
                subscription_domain(self.env, project, project.account_id)
            )

    def action_view_subscriptions(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Subscriptions'),
            'res_model': 'sale.order',
            'view_mode': 'list,form',
            'domain': subscription_domain(self.env, self, self.account_id),
            'context': {'from_project': self.id},
            'target': 'current',
        }


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def action_view_project_subscriptions(self):
        self.ensure_one()
        return self.project_id.action_view_subscriptions()

    def _compute_project_ids(self):
        super()._compute_project_ids()
        for order in self:
            if order.is_subscription and order.project_id:
                order.project_ids |= order.project_id
