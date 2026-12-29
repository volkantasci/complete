# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo.tests import HttpCase, tagged

WAIT_FOR = """
const waitFor = async (pred, what, ms = 25000) => {
    const end = Date.now() + ms;
    while (Date.now() < end) {
        try { if (pred()) return; } catch (e) {}
        await new Promise((r) => setTimeout(r, 100));
    }
    throw new Error('timeout waiting for ' + what);
};
"""


@tagged("post_install", "-at_install")
class TestSocialR28Browser(HttpCase):
    """R28 client-side: mention search passes selected_social_account_ids context."""

    def test_r28_composer_passes_selected_account_ids_in_mention_context(self):
        media = self.env.ref("social.social_media_sandbox_community")
        account = self.env["social.account"].create(
            {
                "name": "R28 Browser Account",
                "social_account_handle": "@r28browser",
                "media_id": media.id,
            }
        )
        post = self.env["social.post"].create(
            {
                "message": "",
                "account_ids": [(6, 0, [account.id])],
                "is_split_per_media": True,
            }
        )
        code = (
            "(async () => {"
            + WAIT_FOR
            + """
            const calls = [];
            const originalSend = XMLHttpRequest.prototype.send;
            XMLHttpRequest.prototype.send = function (body) {
                try {
                    const parsed = JSON.parse(body);
                    const params = parsed && parsed.params;
                    if (
                        params &&
                        params.model === 'social.account' &&
                        params.method === 'search_mention_suggestions'
                    ) {
                        calls.push(params);
                    }
                } catch (e) {}
                return originalSend.apply(this, arguments);
            };
            await waitFor(() => document.querySelector('.o_form_view'), 'social post form');
            await waitFor(
                () => document.querySelector('.o_social_message_textarea'),
                'split message textarea'
            );
            const textarea = document.querySelector('.o_social_message_textarea');
            textarea.value = '@st';
            textarea.dispatchEvent(new Event('input', { bubbles: true }));
            await waitFor(() => calls.length > 0, 'mention suggestion RPC');
            const context = calls[0].kwargs && calls[0].kwargs.context;
            if (!context || !Array.isArray(context.selected_social_account_ids)) {
                throw new Error('missing context: ' + JSON.stringify(calls[0]));
            }
            if (!context.selected_social_account_ids.includes(__ACCOUNT_ID__)) {
                const ids = JSON.stringify(context.selected_social_account_ids);
                throw new Error('selected ids: ' + ids);
            }
            if (calls[0].args[0] !== 'st') {
                throw new Error('search term: ' + JSON.stringify(calls[0].args));
            }
            console.log('test successful');
            })().catch((e) => { console.error(e); });
            """
        ).replace("__ACCOUNT_ID__", str(account.id))
        self.browser_js(
            f"/odoo/action-social.action_social_post/{post.id}",
            code,
            login="admin",
            timeout=120,
        )
