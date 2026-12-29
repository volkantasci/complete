# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo.tests import HttpCase, tagged

WAIT_FOR = """
const waitFor = async (pred, what, ms = 25000) => {
    const end = Date.now() + ms;
    while (Date.now() < end) {
        try { if (pred()) return; } catch (e) {}
        await new Promise((r) => setTimeout(r, 150));
    }
    throw new Error('timeout waiting for ' + what);
};
"""


@tagged("post_install", "-at_install")
class TestWhatsAppR20Browser(HttpCase):
    """R20 client-side: WhatsApp entry in the all-tab channel-type filter."""

    def test_r20_all_tab_channel_type_filter_lists_whatsapp(self):
        code = (
            "(async () => {"
            + WAIT_FOR
            + """
            await waitFor(
                () => document.querySelector('.o-mail-DiscussSystray-class'),
                'discuss systray button'
            );
            document.querySelector('.o-mail-DiscussSystray-class').click();
            await waitFor(
                () => document.querySelector('.o-mail-MessagingMenu'),
                'messaging menu'
            );
            await waitFor(
                () => document.querySelector('.o-mail-MessagingMenu-allTabTypeFilter'),
                'channel-type filter button'
            );
            document.querySelector('.o-mail-MessagingMenu-allTabTypeFilter').click();
            await waitFor(
                () => document.querySelectorAll('.o-mail-MessagingMenu-allTabType').length >= 4,
                'channel-type filter entries'
            );
            const entries = [
                ...document.querySelectorAll('.o-mail-MessagingMenu-allTabType'),
            ].map((el) => el.textContent.trim());
            if (!entries.some((text) => text.includes('WhatsApp'))) {
                throw new Error('WhatsApp missing: ' + JSON.stringify(entries));
            }
            for (const base of ['Direct messages', 'Groups', 'Channels']) {
                if (!entries.some((text) => text.includes(base))) {
                    throw new Error('base filter missing: ' + base);
                }
            }
            console.log('test successful');
            })().catch((e) => { console.error(e); });
            """
        )
        self.browser_js("/odoo/discuss", code, login="admin", timeout=120)
