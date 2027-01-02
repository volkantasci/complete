# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Browser (Chrome) test for the Data Cleaning deduplication UI.

Drives the real Duplicates view: a duplicate pair is found by a rule, the user
opens Merge Details from the queue row, then merges the group from the group
header button (confirmation dialog -> merge -> queue reload).
"""
from odoo import Command
from odoo.tests import HttpCase, tagged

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
async function clickEl(el) {
    if (!el) { throw new Error('clickEl: element is missing'); }
    el.scrollIntoView({ block: 'center', inline: 'center' });
    el.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
}
"""


@tagged("post_install", "-at_install")
class TestDataMergeUi(HttpCase):
    browser_size = "1600x900"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.tag_model = cls.env["res.partner.category"]
        cls.cat_dupe_a = cls.tag_model.create({"name": "ZX-UI Merge Tag"})
        cls.cat_dupe_b = cls.tag_model.create({"name": "ZX-UI Merge Tag"})
        cls.cat_unique = cls.tag_model.create({"name": "ZX-UI Unique Tag"})
        cls.rule = cls.env["data_merge.model"].create(
            {
                "name": "ZX UI Tag Duplicates",
                "res_model_id": cls.env["ir.model"]._get("res.partner.category").id,
                "domain": "[('name', 'ilike', 'ZX-UI Merge Tag')]",
                "rule_ids": [
                    Command.create(
                        {
                            "field_id": cls.env["ir.model.fields"]
                            ._get("res.partner.category", "name")
                            .id,
                            "match_mode": "exact",
                        }
                    )
                ],
            }
        )
        cls.rule.find_duplicates()
        cls.group = cls.env["data_merge.group"].search([("model_id", "=", cls.rule.id)])

    def test_u01_merge_details_dialog_and_group_merge_from_queue(self):
        group = self.group
        self.assertEqual(len(group), 1, "the duplicate rule should create one group")
        group_id = group.id
        self.browser_js(
            "/odoo/action-data_cleaning.action_data_merge_record",
            f"""
            (async () => {{
                {WAIT_HELPER}
                await waitFor(() => document.querySelector('.o_list_view'), 'duplicates list');
                await waitFor(() => document.querySelector('.o_data_row'), 'duplicate rows');
                const row = await waitFor(
                    () => document.querySelector('.o_data_row'), 'first duplicate row'
                );
                const detailsBtn = await waitFor(
                    () => row.querySelector('.o_dm_details_btn'),
                    'Merge Details button'
                );
                clickEl(detailsBtn);
                const dialog = await waitFor(
                    () => document.querySelector('.o_merge_details_dialog'),
                    'Merge Details dialog'
                );
                const title = await waitFor(
                    () => dialog.querySelector('.modal-title'),
                    'dialog title'
                );
                if (!title.textContent.includes('Merge Details')) {{
                    throw new Error('Unexpected dialog title: ' + title.textContent);
                }}
                await waitFor(
                    () => dialog.querySelector('.o_dm_badge_master'),
                    'master badge in merge details'
                );
                // Close the Merge Details dialog before merging from the queue.
                const closeBtn = dialog.querySelector('.btn-close');
                clickEl(closeBtn);
                await waitFor(
                    () => !document.querySelector('.o_merge_details_dialog'),
                    'Merge Details dialog to close'
                );
                // Group header carries the Merge button for the duplicate group.
                const groupBtn = await waitFor(
                    () => document.querySelector('.o_dm_group_merge_btn'),
                    'group Merge button'
                );
                clickEl(groupBtn);
                // Confirmation dialog from the data_merge_list controller.
                const confirm = await waitFor(
                    () => document.querySelector('.modal .modal-footer .btn-primary'),
                    'merge confirmation button'
                );
                clickEl(confirm);
                // Merge reloads the queue: the duplicate rows and group button disappear.
                await waitFor(
                    () => !document.querySelector('.o_data_row'),
                    'duplicate rows to disappear after merge'
                );
                const notice = await waitFor(
                    () => document.querySelector('.o_notification'),
                    'merge notification'
                );
                if (!notice.textContent.includes('merged')) {{
                    throw new Error('Unexpected notification: ' + notice.textContent);
                }}
                console.log('test successful');
            }})().catch((e) => {{ console.error(e); throw e; }});
            """,
            login="admin",
            cookies={"cids": str(self.env.company.id)},
            timeout=180,
        )
        both = self.tag_model.with_context(active_test=False).browse(
            [self.cat_dupe_a.id, self.cat_dupe_b.id]
        )
        self.assertEqual(len(both.exists()), 2)
        self.assertEqual(len(both.filtered("active")), 1)
        self.assertFalse(self.env["data_merge.group"].browse(group_id).exists())
        self.assertTrue(self.cat_unique.exists())
