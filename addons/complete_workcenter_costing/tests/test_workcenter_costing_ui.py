# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests.common import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestWorkcenterCostingUi(HttpCase):
    def test_01_workcenter_form_cost_components_and_report_menu(self):
        self.env.user.group_ids |= self.env.ref('mrp.group_mrp_manager')
        self.env.user.group_ids |= self.env.ref('mrp.group_mrp_routings')
        workcenter = self.env['mrp.workcenter'].create({'name': 'UI Cost WC'})
        self.env['complete.workcenter.cost.component'].create({
            'workcenter_id': workcenter.id,
            'name': 'UI Energy Line',
            'cost_type': 'energy',
            'cost_basis': 'hourly',
            'amount': 10.0,
        })
        self.browser_js(
            f'/odoo/workcenters/{workcenter.id}',
            """
            (async () => {
                const waitFor = async (pred, what, ms = 20000) => {
                    const end = Date.now() + ms;
                    while (Date.now() < end) {
                        try { if (pred()) return; } catch (e) {}
                        await new Promise((r) => setTimeout(r, 100));
                    }
                    throw new Error('timeout waiting for ' + what);
                };
                await waitFor(() => document.querySelector('.o_form_view'), 'workcenter form');
                for (const fieldName of [
                    'monthly_planned_hours',
                    'component_costs_hour',
                    'effective_hourly_cost',
                    'live_cost',
                    'live_hours',
                    'open_workorder_count',
                ]) {
                    await waitFor(
                        () => document.querySelector('.o_form_view [name="' + fieldName + '"]'),
                        'workcenter form field ' + fieldName
                    );
                }
                await waitFor(
                    () => [...document.querySelectorAll('.o_notebook .nav-link')]
                        .some((el) => el.textContent.trim() === 'Cost Components'),
                    'Cost Components tab'
                );
                const tab = [...document.querySelectorAll('.o_notebook .nav-link')]
                    .find((el) => el.textContent.trim() === 'Cost Components');
                tab.click();
                await waitFor(
                    () => [...document.querySelectorAll('.o_field_x2many_list td')]
                        .some((td) => td.textContent.includes('UI Energy Line')),
                    'cost component row'
                );
                console.log('test successful');
            })().catch((e) => { console.error(e); });
            """,
            login='admin',
            timeout=90,
        )
        self.browser_js(
            '/odoo/action-complete_workcenter_costing.workcenter_cost_report_action',
            """
            (async () => {
                const waitFor = async (pred, what, ms = 20000) => {
                    const end = Date.now() + ms;
                    while (Date.now() < end) {
                        try { if (pred()) return; } catch (e) {}
                        await new Promise((r) => setTimeout(r, 100));
                    }
                    throw new Error('timeout waiting for ' + what);
                };
                await waitFor(
                    () => document.querySelector('.o_graph_renderer, .o_pivot_view, .o_list_view'),
                    'Workcenter Cost Analysis view'
                );
                console.log('test successful');
            })().catch((e) => { console.error(e); });
            """,
            login='admin',
            timeout=90,
        )