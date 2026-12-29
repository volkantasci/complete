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
class TestMarketingAutomationR25Browser(HttpCase):
    """R25 client-side: Create Step dialog without expand toggle, form dialog sizes."""

    def _make_campaign(self):
        camp = self.env["marketing.campaign"].create(
            {
                "title": "R25 Browser Flow",
                "name": "R25 Browser Flow",
                "model_id": self.env.ref("base.model_res_partner").id,
                "enroll_type": "domain",
                "enroll_domain": "[]",
            }
        )
        self.env["marketing.activity"].create(
            {
                "campaign_id": camp.id,
                "name": "Root Note",
                "activity_type": "log_note",
                "log_note_body": "Hello",
                "trigger_type": "begin",
            }
        )
        return camp

    def test_r25_create_step_dialog_has_no_expand_toggle_and_medium_delay_form(self):
        camp = self._make_campaign()
        code = (
            "(async () => {"
            + WAIT_FOR
            + """
            await waitFor(() => document.querySelector('.o_mkauto_edge_btn'), 'edge button');
            document.querySelector('.o_mkauto_edge_btn').click();
            await waitFor(
                () => document.querySelector('.o_mkauto_add_step_menu'),
                'add step menu'
            );
            document.querySelector('button[data-step-key="delay"]').click();
            await waitFor(() => document.querySelector('.modal .o_form_view'), 'step dialog');
            if (document.querySelector('.modal .o_expand_button')) {
                throw new Error('Create Step dialog shows an expand toggle');
            }
            const dialog = document.querySelector('.modal .modal-dialog');
            if (!dialog || !dialog.classList.contains('modal-md')) {
                const cls = dialog ? dialog.className : 'no dialog';
                throw new Error('delay dialog is not medium: ' + cls);
            }
            console.log('test successful');
            })().catch((e) => { console.error(e); });
            """
        )
        self.browser_js(
            f"/odoo/action-marketing_automation.marketing_campaign_action/{camp.id}",
            code,
            login="admin",
            timeout=120,
        )

    def test_r25_update_record_form_uses_large_dialog_and_update_path_class(self):
        camp = self._make_campaign()
        code = (
            "(async () => {"
            + WAIT_FOR
            + """
            await waitFor(() => document.querySelector('.o_mkauto_edge_btn'), 'edge button');
            document.querySelector('.o_mkauto_edge_btn').click();
            await waitFor(
                () => document.querySelector('.o_mkauto_add_step_menu'),
                'add step menu'
            );
            const item = document.querySelector('button[data-step-key="object_write"]');
            if (!item) {
                throw new Error('object_write step not in menu');
            }
            item.click();
            await waitFor(
                () => document.querySelector('.modal .o_form_view'),
                'update record dialog'
            );
            const dialog = document.querySelector('.modal .modal-dialog');
            if (!dialog || !dialog.classList.contains('modal-lg')) {
                const cls = dialog ? dialog.className : 'no dialog';
                throw new Error('Update Record form is not large: ' + cls);
            }
            await waitFor(
                () => document.querySelector('.modal .o_ma_update_path'),
                'update path flexible field'
            );
            console.log('test successful');
            })().catch((e) => { console.error(e); });
            """
        )
        self.browser_js(
            f"/odoo/action-marketing_automation.marketing_campaign_action/{camp.id}",
            code,
            login="admin",
            timeout=120,
        )
