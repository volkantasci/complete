# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
from odoo import api, models

# This module's names of the account groups, per language: English, and
# Turkish from docs/modules/accounting-terms-tr.md. Other languages keep core's
# translations of the groups, so that no language loses a name it had.
ACCOUNTING_GROUP_NAMES = {
    "account.group_account_readonly": {"en_US": "Auditor", "tr_TR": "Denetçi"},
    "account.group_account_basic": {
        "en_US": "Billing and Bank Journals",
        "tr_TR": "Faturalama ve Banka Yevmiyeleri",
    },
    "account.group_account_user": {
        "en_US": "Full Accounting",
        "tr_TR": "Tam Muhasebe",
    },
}

# Community's own names of the same groups, in the same languages: English from
# account/security/account_security.xml, Turkish from account/i18n/tr.po (a test
# compares them with those files). A group still carrying one of these, or this
# module's name, gets this module's name; any other value is a name an
# administrator gave and is kept.
COMMUNITY_GROUP_NAMES = {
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


class ResGroups(models.Model):
    _inherit = "res.groups"

    @api.model
    def _account_usability_translate_group_names(self, langs=None):
        """Give the account groups this module's names, language by language,
        where the stored name is still Community's own or this module's (or
        missing): a name an administrator gave is kept.

        :param langs: the language codes to set; English and all installed
            languages when not given. Languages that are not installed are
            skipped, English is always allowed.
        """
        installed = {code for code, _name in self.env["res.lang"].get_installed()}
        installed.add("en_US")
        langs = installed if langs is None else installed.intersection(langs)
        if not langs:
            return
        for xmlid, names in ACCOUNTING_GROUP_NAMES.items():
            group = self.env.ref(xmlid, raise_if_not_found=False)
            if not group:
                continue
            group = group.sudo()
            group.flush_recordset(["name"])
            self.env.cr.execute("SELECT name FROM res_groups WHERE id = %s", [group.id])
            stored = self.env.cr.fetchone()[0] or {}
            community = COMMUNITY_GROUP_NAMES[xmlid]
            translations = {}
            for lang in langs:
                if lang not in names:
                    continue
                current = stored.get(lang)
                if current in (None, community.get(lang), names[lang]):
                    translations[lang] = names[lang]
            translations = {
                lang: name
                for lang, name in translations.items()
                if stored.get(lang) != name
            }
            if translations:
                group.update_field_translations("name", translations)
