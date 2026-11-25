from odoo.tests import TransactionCase


class TestAccountUsability(TransactionCase):
    def test_accounting_groups(self):
        privilege = self.env.ref("account.res_groups_privilege_accounting")
        group_user = self.env.ref("account.group_account_user")
        group_readonly = self.env.ref("account.group_account_readonly")
        group_manager = self.env.ref("account.group_account_manager")
        # Full accounting groups are selectable in the user form
        self.assertEqual(group_user.privilege_id, privilege)
        self.assertEqual(group_readonly.privilege_id, privilege)
        # The accountant (manager) has the full accounting features
        self.assertIn(group_user, group_manager.all_implied_ids)

    def test_accounting_group_names_and_manager(self):
        """security/res_groups.xml names the core groups and makes the
        administrator imply the full accounting features directly."""
        groups = self.env["res.groups"].with_context(lang="en_US")
        expected_names = {
            "account.group_account_readonly": "Auditor",
            "account.group_account_basic": "Billing and Bank Journals",
            "account.group_account_user": "Full Accounting",
        }
        for xmlid, name in expected_names.items():
            with self.subTest(group=xmlid):
                self.assertEqual(groups.browse(self.env.ref(xmlid).id).name, name)
        manager = self.env.ref("account.group_account_manager")
        self.assertIn(self.env.ref("account.group_account_user"), manager.implied_ids)
        self.assertNotIn(
            self.env.ref("account.group_account_invoice"), manager.implied_ids
        )

    def test_settings(self):
        settings = self.env["res.config.settings"].create(
            {
                "anglo_saxon_accounting": True,
                "fiscalyear_last_day": 30,
                "fiscalyear_last_month": "6",
            }
        )
        settings.execute()
        company = self.env.company
        self.assertTrue(company.anglo_saxon_accounting)
        self.assertEqual(company.fiscalyear_last_day, 30)
        self.assertEqual(company.fiscalyear_last_month, "6")
