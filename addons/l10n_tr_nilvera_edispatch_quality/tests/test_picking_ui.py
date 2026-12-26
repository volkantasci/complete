# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
# ruff: noqa: E501
"""Headless Chrome checks for the batch 042 Nilvera picking form and list (A12, A13)."""
from odoo import Command
from odoo.tests import HttpCase, tagged

from .ui_data import build_scene, make_partner, make_picking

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


@tagged("post_install", "-at_install", "post_install_l10n")
class TestTrNilveraPickingUI(HttpCase):
    browser_size = "1600x900"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.scene = build_scene(cls.env)
        cls.company = cls.scene["company"]
        cls.waiting_ready = cls.scene["waiting_ready"]
        cls.ready_not_sent = cls.scene["ready_not_sent"]
        cls.list_rows = cls.scene["list_rows"]

    def _form_url(self, pick, company=None):
        company = company or self.company
        return (
            f"/odoo/action-stock.action_picking_tree_all/{pick.id}"
            f"?cids={company.id}"
        )

    def test_a12_waiting_ready_form_button_row_and_badges(self):
        self.assertTrue(self.waiting_ready.l10n_tr_nilvera_response_ready)
        self.browser_js(
            self._form_url(self.waiting_ready),
            f"""
            (async () => {{
                {WAIT_HELPER}
                await waitFor(() => document.querySelector('.o_form_view'), 'picking form');
                const sendBtn = await waitFor(
                    () => Array.from(document.querySelectorAll('.o_form_view button'))
                        .find((b) => (b.textContent || '').trim() === 'Send Dispatch Response'),
                    'Send Dispatch Response header button'
                );
                if (!sendBtn.offsetParent) {{ throw new Error('Send Dispatch Response button is hidden'); }}
                const respDiv = await waitFor(
                    () => document.querySelector('div[name="nilvera_response_div"]'),
                    'response status row'
                );
                const badge = await waitFor(
                    () => respDiv.querySelector('.badge'),
                    'response status badge'
                );
                if ((badge.textContent || '').trim() !== 'Response Waiting') {{
                    throw new Error('Badge text: ' + badge.textContent);
                }}
                if (!badge.classList.contains('text-bg-warning')) {{
                    throw new Error('Waiting badge classes: ' + badge.className);
                }}
                const refresh = respDiv.querySelector('button[name="action_l10n_tr_nilvera_get_response_status"]');
                if (!refresh || !refresh.offsetParent) {{
                    throw new Error('Refresh icon missing for waiting response');
                }}
                const labels = Array.from(document.querySelectorAll('.o_form_view .o_form_label'));
                const opLabel = labels.find((el) => (el.textContent || '').includes('Operation Type'));
                const respLabel = labels.find((el) => (el.textContent || '').includes('Nilvera Response Status'));
                if (!opLabel || !respLabel) {{ throw new Error('Form labels missing'); }}
                const opRect = opLabel.getBoundingClientRect();
                const respRect = respLabel.getBoundingClientRect();
                if (respRect.top <= opRect.top) {{ throw new Error('Response row is not below Operation Type'); }}
                if (Math.abs(respRect.left - opRect.left) > 4) {{
                    throw new Error('Response row is not in the Operation Type column');
                }}
                console.log('test successful');
            }})().catch((e) => {{ console.error(e); throw e; }});
            """,
            login="admin",
            cookies={"cids": str(self.company.id)},
            timeout=120,
        )

    def test_a12_ready_not_sent_row_and_outgoing_visibility(self):
        self.assertTrue(self.ready_not_sent.l10n_tr_nilvera_response_ready)
        self.browser_js(
            self._form_url(self.ready_not_sent),
            f"""
            (async () => {{
                {WAIT_HELPER}
                await waitFor(() => document.querySelector('.o_form_view'), 'picking form');
                const sendBtn = await waitFor(
                    () => Array.from(document.querySelectorAll('.o_form_view button'))
                        .find((b) => (b.textContent || '').trim() === 'Send Dispatch Response'),
                    'Send Dispatch Response header button'
                );
                if (!sendBtn.offsetParent) {{ throw new Error('Send button hidden for ready not-sent'); }}
                const respDiv = await waitFor(
                    () => document.querySelector('div[name="nilvera_response_div"]'),
                    'not-sent ready response row'
                );
                const badge = await waitFor(() => respDiv.querySelector('.badge'), 'badge');
                if ((badge.textContent || '').trim() !== 'Not sent') {{
                    throw new Error('Expected Not sent badge, got: ' + badge.textContent);
                }}
                if (!badge.classList.contains('text-bg-300')) {{
                    throw new Error('Muted badge classes: ' + badge.className);
                }}
                if (!respDiv.querySelector('button[name="action_l10n_tr_nilvera_get_response_status"]')) {{
                    throw new Error('Refresh icon missing for not-sent response row');
                }}
                console.log('test successful');
            }})().catch((e) => {{ console.error(e); throw e; }});
            """,
            login="admin",
            cookies={"cids": str(self.company.id)},
            timeout=120,
        )
        # Not-supplied incoming without checks keeps the row hidden.
        hidden = self.list_rows[1]
        self.assertFalse(hidden.l10n_tr_nilvera_response_ready)
        self.browser_js(
            self._form_url(hidden),
            f"""
            (async () => {{
                {WAIT_HELPER}
                await waitFor(() => document.querySelector('.o_form_view'), 'picking form');
                const labels = Array.from(document.querySelectorAll('.o_form_view .o_form_label'));
                if (labels.some((el) => (el.textContent || '').includes('Nilvera Response Status'))) {{
                    throw new Error('Response row visible for not-ready incoming');
                }}
                if (Array.from(document.querySelectorAll('.o_form_view button'))
                    .some((b) => (b.textContent || '').trim() === 'Send Dispatch Response')) {{
                    throw new Error('Send button visible for not-ready incoming');
                }}
                console.log('test successful');
            }})().catch((e) => {{ console.error(e); throw e; }});
            """,
            login="admin",
            cookies={"cids": str(self.company.id)},
            timeout=120,
        )
        # Outgoing: row shown only after a successful send.
        sent = self.scene["outgoing_sent"]
        draft = self.scene["outgoing_draft"]
        self.browser_js(
            self._form_url(sent),
            f"""
            (async () => {{
                {WAIT_HELPER}
                await waitFor(() => document.querySelector('.o_form_view'), 'outgoing form');
                await waitFor(
                    () => document.querySelector('div[name="nilvera_response_div"] .badge'),
                    'outgoing response row'
                );
                if (document.querySelector('div[name="nilvera_response_div"] button[name="action_l10n_tr_nilvera_get_response_status"]')) {{
                    throw new Error('Refresh icon visible for settled response');
                }}
                console.log('test successful');
            }})().catch((e) => {{ console.error(e); throw e; }});
            """,
            login="admin",
            cookies={"cids": str(self.company.id)},
            timeout=120,
        )
        self.browser_js(
            self._form_url(draft),
            f"""
            (async () => {{
                {WAIT_HELPER}
                await waitFor(() => document.querySelector('.o_form_view'), 'outgoing draft form');
                const labels = Array.from(document.querySelectorAll('.o_form_view .o_form_label'));
                if (labels.some((el) => (el.textContent || '').includes('Nilvera Response Status'))) {{
                    throw new Error('Response row visible for outgoing draft');
                }}
                console.log('test successful');
            }})().catch((e) => {{ console.error(e); throw e; }});
            """,
            login="admin",
            cookies={"cids": str(self.company.id)},
            timeout=120,
        )

    def test_a13_optional_response_status_list_column(self):
        us = self.env.ref("base.us")
        us_company = self.env["res.company"].create(
            {"name": "US Test Warehouse", "country_id": us.id}
        )
        us_warehouse = self.env["stock.warehouse"].search(
            [("company_id", "=", us_company.id)], limit=1
        )
        us_partner = make_partner(self.env, us_company, name="US Test Partner")
        us_pick = make_picking(
            self.env, us_company, us_warehouse, us_partner, None,
            incoming=True, uuid="uuid-ui-us", response_status="waiting",
        )
        self.browser_js(
            f"/odoo/action-stock.action_picking_tree_all?cids={self.company.id}",
            f"""
            (async () => {{
                {WAIT_HELPER}
                await waitFor(() => document.querySelector('.o_list_view'), 'transfer list');
                await waitFor(() => document.querySelectorAll('.o_data_row').length >= 1, 'list rows');
                if (document.querySelector('th[data-name="l10n_tr_nilvera_response_status"]')) {{
                    throw new Error('Response status column visible by default');
                }}
                const toggle = await waitFor(
                    () => document.querySelector('.o_optional_columns_dropdown_toggle'),
                    'optional columns toggle'
                );
                toggle.click();
                const respCb = await waitFor(
                    () => document.querySelector('.o_optional_columns_dropdown input[name="l10n_tr_nilvera_response_status"]'),
                    'response status optional checkbox'
                );
                respCb.click();
                const sendCb = await waitFor(
                    () => document.querySelector('.o_optional_columns_dropdown input[name="l10n_tr_nilvera_send_status"]'),
                    'send status optional checkbox'
                );
                sendCb.click();
                await waitFor(
                    () => document.querySelector('th[data-name="l10n_tr_nilvera_response_status"]'),
                    'response status header'
                );
                const headers = Array.from(document.querySelectorAll('.o_list_table thead th[data-name]'))
                    .map((th) => th.getAttribute('data-name'));
                const sendIdx = headers.indexOf('l10n_tr_nilvera_send_status');
                const respIdx = headers.indexOf('l10n_tr_nilvera_response_status');
                if (sendIdx < 0 || respIdx !== sendIdx + 1) {{
                    throw new Error('Column order wrong: ' + JSON.stringify(headers));
                }}
                const findRow = (ref) => Array.from(document.querySelectorAll('.o_data_row')).find((row) => {{
                    const cell = row.querySelector('td[name="name"]');
                    return cell && (cell.textContent || '').includes(ref);
                }});
                const trRow = findRow({self.waiting_ready.name!r});
                const trCell = trRow && trRow.querySelector('td[name="l10n_tr_nilvera_response_status"]');
                if (!trCell) {{
                    throw new Error('Turkish response status cell missing for {self.waiting_ready.name}');
                }}
                const trBadge = trCell.querySelector('.badge');
                if (!trBadge || (trBadge.textContent || '').trim() !== 'Response Waiting'
                    || !trBadge.classList.contains('text-bg-warning')) {{
                    throw new Error('Turkish row badge mismatch: ' + (trBadge && trBadge.outerHTML));
                }}
                const acceptedRow = findRow({self.list_rows[2].name!r});
                const acceptedCell = acceptedRow && acceptedRow.querySelector(
                    'td[name="l10n_tr_nilvera_response_status"] .badge'
                );
                if (!acceptedCell || !acceptedCell.classList.contains('text-bg-success')) {{
                    throw new Error('Accepted row badge mismatch: ' + (acceptedCell && acceptedCell.outerHTML));
                }}
                const rejectedRow = findRow({self.list_rows[3].name!r});
                const rejectedCell = rejectedRow && rejectedRow.querySelector(
                    'td[name="l10n_tr_nilvera_response_status"] .badge'
                );
                if (!rejectedCell || !rejectedCell.classList.contains('text-bg-danger')) {{
                    throw new Error('Rejected row badge mismatch: ' + (rejectedCell && rejectedCell.outerHTML));
                }}
                const errorRow = findRow({self.list_rows[4].name!r});
                const errorCell = errorRow && errorRow.querySelector(
                    'td[name="l10n_tr_nilvera_response_status"] .badge'
                );
                if (!errorCell || !errorCell.classList.contains('text-bg-danger')) {{
                    throw new Error('Error row badge mismatch: ' + (errorCell && errorCell.outerHTML));
                }}
                const sentRow = findRow({self.list_rows[5].name!r});
                const sentCell = sentRow && sentRow.querySelector(
                    'td[name="l10n_tr_nilvera_response_status"] .badge'
                );
                if (!sentCell || !sentCell.classList.contains('text-bg-warning')) {{
                    throw new Error('Sent row badge mismatch: ' + (sentCell && sentCell.outerHTML));
                }}
                const autoRow = findRow({self.list_rows[6].name!r});
                const autoCell = autoRow && autoRow.querySelector(
                    'td[name="l10n_tr_nilvera_response_status"] .badge'
                );
                if (!autoCell || !autoCell.classList.contains('text-bg-success')) {{
                    throw new Error('Accepted-automatically row badge mismatch: ' + (autoCell && autoCell.outerHTML));
                }}
                const notSentRow = findRow({self.ready_not_sent.name!r});
                const notSentCell = notSentRow && notSentRow.querySelector(
                    'td[name="l10n_tr_nilvera_response_status"] .badge'
                );
                if ((notSentCell && !notSentCell.classList.contains('text-bg-300'))
                    || !(notSentCell && (notSentCell.textContent || '').trim() === 'Not sent')) {{
                    throw new Error('Not-sent row badge mismatch: ' + (notSentCell && notSentCell.outerHTML));
                }}
                const waitingRow = findRow({self.list_rows[0].name!r});
                const waitingCell = waitingRow && waitingRow.querySelector(
                    'td[name="l10n_tr_nilvera_response_status"] .badge'
                );
                if (!waitingCell || !waitingCell.classList.contains('text-bg-warning')) {{
                    throw new Error('Waiting row badge mismatch: ' + (waitingCell && waitingCell.outerHTML));
                }}
                console.log('test successful');
            }})().catch((e) => {{ console.error(e); throw e; }});
            """,
            login="admin",
            cookies={"cids": str(self.company.id)},
            timeout=120,
        )
        self.env.ref("base.user_admin").write(
            {"company_ids": [Command.link(us_company.id)]}
        )
        self.browser_js(
            f"/odoo/action-stock.action_picking_tree_all?cids={us_company.id}",
            f"""
            (async () => {{
                {WAIT_HELPER}
                await waitFor(() => document.querySelector('.o_list_view'), 'US transfer list');
                await waitFor(
                    () => Array.from(document.querySelectorAll('.o_data_row td[name="name"]'))
                        .some((td) => (td.textContent || '').includes({us_pick.name!r})),
                    'US picking row'
                );
                if (document.querySelector('th[data-name="l10n_tr_nilvera_response_status"]')) {{
                    throw new Error('Response status column visible by default for US list');
                }}
                const toggle = await waitFor(
                    () => document.querySelector('.o_optional_columns_dropdown_toggle'),
                    'optional columns toggle'
                );
                toggle.click();
                const respCb = await waitFor(
                    () => document.querySelector('.o_optional_columns_dropdown input[name="l10n_tr_nilvera_response_status"]'),
                    'response status optional checkbox'
                );
                respCb.click();
                await waitFor(
                    () => document.querySelector('th[data-name="l10n_tr_nilvera_response_status"]'),
                    'response status header'
                );
                const usRow = Array.from(document.querySelectorAll('.o_data_row')).find((row) => {{
                    const cell = row.querySelector('td[name="name"]');
                    return cell && (cell.textContent || '').includes({us_pick.name!r});
                }});
                if (!usRow) {{ throw new Error('US row missing after enabling column'); }}
                const usCell = usRow.querySelector('td[name="l10n_tr_nilvera_response_status"]');
                if (!usCell) {{ throw new Error('US row cell not rendered'); }}
                if ((usCell.textContent || '').trim() !== '' || usCell.querySelector('.badge')) {{
                    throw new Error('Response status shown for a non-Turkish record');
                }}
                console.log('test successful');
            }})().catch((e) => {{ console.error(e); throw e; }});
            """,
            login="admin",
            cookies={"cids": str(us_company.id)},
            timeout=120,
        )
