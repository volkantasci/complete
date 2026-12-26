# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Browser (Chrome) checks for the MPS zero-quantity cell styling (scenario A9).

Zero values render muted while the cell is not focused; focusing a zero
forecast or replenish input switches the text to the normal foreground colour
and blurring mutes it again. Light and dark themes are both exercised.
"""
from odoo import Command
from odoo.tests import HttpCase, tagged

ACTION_URL = "/odoo/action-mrp_mps.action_mrp_mps"

WAIT_HELPER = """
async function waitFor(predicate, label, timeoutMs = 30000) {
    const start = Date.now();
    while (Date.now() - start < timeoutMs) {
        let hit = null;
        try { hit = predicate(); } catch (e) { hit = null; }
        if (hit) { return hit; }
        await new Promise((r) => setTimeout(r, 150));
    }
    throw new Error('Timed out waiting for: ' + label);
}
"""

CHECK_JS = """
(async () => {
    __WAIT__
    const workspace = await waitFor(
        () => document.querySelector('.o_mps_workspace .o_mps_table'),
        'MPS workspace'
    );
    await waitFor(
        () => document.querySelectorAll('.o_mps_input.o_mps_forecast_input').length > 0,
        'MPS forecast inputs'
    );
    await waitFor(
        () => document.querySelectorAll('.o_mps_input.o_mps_replenish_input').length > 0,
        'MPS replenish inputs'
    );
    const wsStyle = getComputedStyle(workspace);
    const probe = document.createElement('span');
    probe.style.color = wsStyle.getPropertyValue('--mps-zero').trim();
    workspace.appendChild(probe);
    const mutedColor = getComputedStyle(probe).color;
    probe.remove();
    if (!mutedColor || mutedColor === wsStyle.color) {
        throw new Error(
            'muted zero colour must differ from normal foreground: '
            + mutedColor + ' vs ' + wsStyle.color
        );
    }
    const visible = (el) => el.offsetParent !== null;
    const normalColorFor = (el) => {
        const hadZero = el.classList.contains('o_mps_zero');
        el.classList.remove('o_mps_zero');
        const color = getComputedStyle(el).color;
        if (hadZero) {
            el.classList.add('o_mps_zero');
        }
        return color;
    };
    const assertMuted = (el, label) => {
        if (!el.classList.contains('o_mps_zero')) {
            throw new Error(label + ': o_mps_zero class missing');
        }
        const color = getComputedStyle(el).color;
        if (color !== mutedColor) {
            throw new Error(label + ': expected muted ' + mutedColor + ', got ' + color);
        }
    };
    const assertFocused = (el, expected, label) => {
        const color = getComputedStyle(el).color;
        if (color === mutedColor) {
            throw new Error(label + ': focused zero cell must not be muted');
        }
        if (color !== expected) {
            throw new Error(label + ': expected normal ' + expected + ', got ' + color);
        }
    };
    const forecastInputs = [
        ...document.querySelectorAll('.o_mps_input.o_mps_forecast_input'),
    ].filter(visible);
    const zeroForecast = forecastInputs.filter(
        (el) => Number(el.value || 0) === 0 && !el.disabled
    );
    const nonZeroForecast = forecastInputs.filter(
        (el) => Number(el.value || 0) !== 0 && !el.disabled
    );
    if (!zeroForecast.length || !nonZeroForecast.length) {
        throw new Error(
            'need both zero and non-zero forecast inputs: '
            + zeroForecast.length + '/' + nonZeroForecast.length
        );
    }
    // Unfocused zero cells are muted; non-zero cells render in the normal colour.
    const zeroForecastInput = zeroForecast[0];
    const zeroForecastNormal = normalColorFor(zeroForecastInput);
    assertMuted(zeroForecastInput, 'unfocused zero forecast input');
    if (zeroForecastNormal === mutedColor) {
        throw new Error('zero forecast normal colour must differ from muted');
    }
    if (normalColorFor(nonZeroForecast[0]) !== zeroForecastNormal) {
        throw new Error('non-zero forecast input must keep the normal foreground');
    }
    // Focusing a zero forecast cell switches it to the normal foreground colour.
    zeroForecastInput.focus();
    if (document.activeElement !== zeroForecastInput) {
        throw new Error('zero forecast input did not receive focus');
    }
    assertFocused(zeroForecastInput, zeroForecastNormal, 'focused zero forecast input');
    zeroForecastInput.blur();
    assertMuted(zeroForecastInput, 'blurred zero forecast input');
    // The same rule applies to a zero replenish input.
    const replenishInputs = [
        ...document.querySelectorAll('.o_mps_input.o_mps_replenish_input'),
    ].filter(visible);
    const zeroReplenish = replenishInputs.filter(
        (el) => Number(el.value || 0) === 0 && !el.disabled
    );
    const nonZeroReplenish = replenishInputs.filter(
        (el) => Number(el.value || 0) !== 0 && !el.disabled
    );
    if (!zeroReplenish.length || !nonZeroReplenish.length) {
        throw new Error(
            'need both zero and non-zero replenish inputs: '
            + zeroReplenish.length + '/' + nonZeroReplenish.length
        );
    }
    const zeroReplenishInput = zeroReplenish[0];
    const zeroReplenishNormal = normalColorFor(zeroReplenishInput);
    assertMuted(zeroReplenishInput, 'unfocused zero replenish input');
    zeroReplenishInput.focus();
    assertFocused(
        zeroReplenishInput,
        zeroReplenishNormal,
        'focused zero replenish input'
    );
    zeroReplenishInput.blur();
    assertMuted(zeroReplenishInput, 'blurred zero replenish input');
    // Zero cells outside inputs are muted as well.
    const zeroCell = await waitFor(
        () => document.querySelector('.o_mps_zero:not(input)'),
        'muted zero cell'
    );
    if (getComputedStyle(zeroCell).color !== mutedColor) {
        throw new Error(
            'zero value cell: expected muted ' + mutedColor + ', got '
            + getComputedStyle(zeroCell).color
        );
    }
    // A non-zero replenish cell keeps its baseline state fill.
    const stateCell = nonZeroReplenish.find(
        (el) => el.classList.contains('o_mps_to_launch')
    ) || nonZeroReplenish[0];
    if (stateCell.classList.contains('o_mps_to_launch')) {
        probe.style.backgroundColor = wsStyle.getPropertyValue('--mps-ready-bg').trim();
        workspace.appendChild(probe);
        const expectedBg = getComputedStyle(probe).backgroundColor;
        probe.remove();
        const stateBg = getComputedStyle(stateCell).backgroundColor;
        if (stateBg !== expectedBg) {
            throw new Error(
                'to-launch replenish cell: expected fill '
                + expectedBg + ', got ' + stateBg
            );
        }
    }
    console.log('test successful');
})().catch((e) => { console.error(e); throw e; });
"""


@tagged('post_install', '-at_install')
class TestMpsZeroCellUi(HttpCase):
    browser_size = "1600x900"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.admin = cls.env.ref('base.user_admin')
        cls.admin.write({
            'lang': 'en_US',
            'group_ids': [
                Command.link(cls.env.ref('mrp.group_mrp_manager').id),
            ],
        })
        cls.has_theme = 'color_scheme' in cls.env['res.users.settings']._fields
        cls.warehouse = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.company.id)], limit=1
        )
        for index in range(2):
            product = cls.env['product.product'].create({
                'name': 'MPS Zero UI Product %s' % (index + 1),
                'type': 'consu',
                'is_storable': True,
                'standard_price': 1.0,
            })
            schedule = cls.env['mrp.production.schedule'].create({
                'product_id': product.id,
                'warehouse_id': cls.warehouse.id,
                'company_id': cls.company.id,
                'forecast_target_qty': 10.0,
                'replenish_trigger': 'manual',
            })
            schedule.set_forecast_qty(0, 10.0 * (index + 1))
        cls.env.flush_all()

    def _check_scheme(self, scheme):
        settings = self.env['res.users.settings']._find_or_create_for_user(self.admin)
        settings.color_scheme = scheme
        code = CHECK_JS.replace("__WAIT__", WAIT_HELPER)
        self.browser_js(
            ACTION_URL,
            code,
            login="admin",
            cookies={
                "cids": str(self.company.id),
                "color_scheme": scheme,
            },
            timeout=120,
        )

    def test_a9_zero_quantity_cell_focus_styling(self):
        """A9 UI: zero cells are muted only while unfocused in light and dark."""
        self._check_scheme('light')
        if self.has_theme:
            self._check_scheme('dark')