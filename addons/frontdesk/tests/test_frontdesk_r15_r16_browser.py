# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo.tests import HttpCase, tagged

WAIT_FOR = """
const waitFor = async (pred, what, ms = 20000) => {
    const end = Date.now() + ms;
    while (Date.now() < end) {
        try { if (pred()) return; } catch (e) {}
        await new Promise((r) => setTimeout(r, 100));
    }
    throw new Error('timeout waiting for ' + what);
};
"""


@tagged("post_install", "-at_install")
class TestFrontdeskR15R16Browser(HttpCase):
    """R15/R16 client-side: station form labels and kiosk pre-wrap notice."""

    def test_r15_r16_station_form_and_kiosk_privacy_browser(self):
        station = self.env["frontdesk.frontdesk"].create(
            {
                "name": "Browser Privacy Desk",
                "responsible_ids": [(6, 0, [self.env.ref("base.user_admin").id])],
                "privacy_notice": "We record your visit only to keep the building safe.",
                "privacy_notice_details": "First paragraph.\n\nSecond paragraph.\nThird line.",
            }
        )
        form_code = (
            "(async () => {"
            + WAIT_FOR
            + """
            await waitFor(() => document.querySelector('.o_form_view'), 'form');
            await waitFor(
                () => [...document.querySelectorAll('.o_notebook .nav-link')].some(
                    (el) => el.textContent.trim() === 'Settings'
                ),
                'Settings tab'
            );
            [...document.querySelectorAll('.o_notebook .nav-link')]
                .find((el) => el.textContent.trim() === 'Settings')
                .click();
            const labelTexts = (prefix) =>
                [...document.querySelectorAll('label[for^="' + prefix + '"]')]
                    .map((l) => l.textContent.trim())
                    .filter(Boolean);
            await waitFor(
                () => labelTexts('ask_company').includes('Company'),
                'Company label'
            );
            if (labelTexts('ask_company').some((t) => t === 'Organization')) {
                throw new Error('old Organization label still rendered');
            }
            if (!labelTexts('notify_email').includes('Notify by Email')) {
                throw new Error(
                    'notify label: ' + JSON.stringify(labelTexts('notify_email'))
                );
            }
            console.log('test successful');
            })().catch((e) => { console.error(e); });
            """
        )
        self.browser_js(
            f"/odoo/action-frontdesk.action_frontdesk_station/{station.id}",
            form_code,
            login="admin",
            timeout=90,
        )
        kiosk_code = (
            "(async () => {"
            + WAIT_FOR
            + """
            await waitFor(
                () => document.querySelector('.o_frontdesk_readmore_btn'),
                'kiosk Read more button'
            );
            document.querySelector('.o_frontdesk_readmore_btn').click();
            await waitFor(
                () => document.querySelector('.o_frontdesk_prewrap'),
                'privacy notice paragraph'
            );
            const para = document.querySelector('.o_frontdesk_prewrap');
            const ws = getComputedStyle(para).whiteSpace;
            if (ws !== 'pre-wrap' && ws !== 'break-spaces') {
                throw new Error('privacy notice white-space: ' + ws);
            }
            if (!para.textContent.includes('First paragraph.')) {
                throw new Error('privacy details text missing');
            }
            console.log('test successful');
            })().catch((e) => { console.error(e); });
            """
        )
        self.browser_js(
            f"/kiosk/{station.id}/{station.access_token}",
            kiosk_code,
            login="admin",
            timeout=90,
        )
