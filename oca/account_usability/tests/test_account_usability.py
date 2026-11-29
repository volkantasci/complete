import re

from odoo.tests import TransactionCase
from odoo.tools import file_open
from odoo.tools.convert import convert_file

# Community's own names (account/security/account_security.xml, account/i18n/tr.po)
COMMUNITY_NAMES = {
    "account.group_account_readonly": {
        "en_US": "Show Accounting Features - Readonly",
        "tr_TR": "Muhasebe Özelliklerini Göster - Salt Okunur",
    },
    "account.group_account_basic": {"en_US": "Basic", "tr_TR": "Temel"},
    "account.group_account_user": {
        "en_US": "Show Full Accounting Features",
        "tr_TR": "Bütün Muhasebe Hesaplarını Göster",
    },
}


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
        Another language keeps core's names of the three groups."""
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
                "account.group_account_basic": "Basique",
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

    def _group_names(self, xmlid):
        group = self.env.ref(xmlid)
        group.flush_recordset(["name"])
        self.env.cr.execute("SELECT name FROM res_groups WHERE id = %s", [group.id])
        return self.env.cr.fetchone()[0]

    def _update_module(self):
        """What a module update and a term reload run: this module's
        security/res_groups.xml, then the account terms for Turkish."""
        convert_file(
            self.env, "account_usability", "security/res_groups.xml", {}, "update"
        )
        self.env["ir.module.module"]._load_module_terms(
            ["account", "account_usability"], ["tr_TR"]
        )

    def test_accounting_group_names_of_an_administrator_kept(self):
        """A name an administrator gave a group (in English, in Turkish) survives
        a module update and a term reload; a name still Community's (or this
        module's) becomes this module's name, language by language."""
        self.env["res.lang"]._activate_lang("tr_TR")
        readonly = self.env.ref("account.group_account_readonly")
        basic = self.env.ref("account.group_account_basic")
        user = self.env.ref("account.group_account_user")
        # an administrator renames the auditor group in both languages, and
        # the full accounting group in English only
        readonly.update_field_translations(
            "name", {"en_US": "Internal Auditor", "tr_TR": "İç Denetçi"}
        )
        user.update_field_translations("name", {"en_US": "Accountant"})
        # the full accounting group's Turkish name and the billing group's
        # names are Community's own again
        community_user_tr = COMMUNITY_NAMES["account.group_account_user"]["tr_TR"]
        user.update_field_translations("name", {"tr_TR": community_user_tr})
        basic.update_field_translations(
            "name", COMMUNITY_NAMES["account.group_account_basic"]
        )
        self._update_module()
        names = self._group_names("account.group_account_readonly")
        self.assertEqual(names["en_US"], "Internal Auditor")
        self.assertEqual(names["tr_TR"], "İç Denetçi")
        names = self._group_names("account.group_account_user")
        self.assertEqual(names["en_US"], "Accountant")
        self.assertEqual(names["tr_TR"], "Tam Muhasebe")
        names = self._group_names("account.group_account_basic")
        self.assertEqual(names["en_US"], "Billing and Bank Journals")
        self.assertEqual(names["tr_TR"], "Faturalama ve Banka Yevmiyeleri")
        # a second update changes nothing
        self._update_module()
        self.assertEqual(
            self._group_names("account.group_account_readonly")["tr_TR"], "İç Denetçi"
        )
        self.assertEqual(
            self._group_names("account.group_account_user")["en_US"], "Accountant"
        )

    def test_community_group_names_match_account(self):
        """COMMUNITY_GROUP_NAMES are the names the account module gives: its
        security XML in English, its tr.po in Turkish."""
        from ..models.res_groups import (  # noqa: PLC0415
            ACCOUNTING_GROUP_NAMES,
            COMMUNITY_GROUP_NAMES,
        )

        self.assertEqual(COMMUNITY_GROUP_NAMES, COMMUNITY_NAMES)
        with file_open("account/security/account_security.xml") as f:
            xml = f.read()
        with file_open("account/i18n/tr.po") as f:
            po = f.read()
        for xmlid, names in COMMUNITY_GROUP_NAMES.items():
            record_id = xmlid.split(".")[1]
            with self.subTest(group=xmlid):
                match = re.search(
                    r'<record id="%s" model="res.groups">\s*'
                    r'<field name="name">([^<]*)</field>' % record_id,
                    xml,
                )
                self.assertEqual(match.group(1), names["en_US"])
                match = re.search(
                    r"#: model:res.groups,name:%s\n"
                    r'msgid "([^"]*)"\nmsgstr "([^"]*)"' % re.escape(xmlid),
                    po,
                )
                self.assertEqual(match.group(1), names["en_US"])
                self.assertEqual(match.group(2), names["tr_TR"])
                self.assertIn(xmlid, ACCOUNTING_GROUP_NAMES)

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
