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

    def test_accounting_group_names_translated(self):
        """Once Turkish is installed (the account terms loaded for it), the
        groups read the Turkish names of the glossary, not core's Turkish names.
        Another language keeps core's names of Auditor and Full Accounting and
        shows the English name of Billing and Bank Journals."""
        for code in ("tr_TR", "fr_FR"):
            self.env["res.lang"]._activate_lang(code)
        self.env["ir.module.module"]._load_module_terms(
            ["account", "account_usability"], ["tr_TR", "fr_FR"]
        )
        expected = {
            "tr_TR": {
                "account.group_account_readonly": "Denetçi",
                "account.group_account_basic": "Faturalama ve Banka Yevmiyeleri",
                "account.group_account_user": "Tam Muhasebe",
            },
            "fr_FR": {
                "account.group_account_readonly": (
                    "Afficher les fonctionnalités de comptabilité - Lecture seule"
                ),
                "account.group_account_basic": "Billing and Bank Journals",
                "account.group_account_user": (
                    "Montrer les fonctions de comptabilité complètes"
                ),
            },
        }
        for lang, names in expected.items():
            groups = self.env["res.groups"].with_context(lang=lang)
            for xmlid, name in names.items():
                with self.subTest(lang=lang, group=xmlid):
                    group = groups.browse(self.env.ref(xmlid).id)
                    self.assertEqual(group.name, name)
        english = self.env["res.groups"].with_context(lang="en_US")
        self.assertEqual(
            english.browse(self.env.ref("account.group_account_readonly").id).name,
            "Auditor",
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
