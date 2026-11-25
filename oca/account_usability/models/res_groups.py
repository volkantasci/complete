# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
from odoo import api, models

# The names security/res_groups.xml gives to the account groups, in the
# languages that need more than the English name written there. A value of
# False drops the language's translation, so that the English name shows:
# core's translations of group_account_basic say "Basic", which does not say
# what the group gives (billing and bank journals). Core's translations of the
# two other groups ("Show Accounting Features - Readonly", "Show Full
# Accounting Features") say what Auditor and Full Accounting say: they stay.
ACCOUNTING_GROUP_NAMES = {
    "account.group_account_readonly": {"tr_TR": "Denetçi"},
    "account.group_account_basic": {
        "tr_TR": "Faturalama ve Banka Yevmiyeleri",
        "*": False,
    },
    "account.group_account_user": {"tr_TR": "Tam Muhasebe"},
}


class ResGroups(models.Model):
    _inherit = "res.groups"

    @api.model
    def _account_usability_translate_group_names(self, langs=None):
        """Set the translated names of the account groups.

        :param langs: the language codes to set; all installed languages when
            not given. Languages that are not installed are skipped.
        """
        installed = {code for code, _name in self.env["res.lang"].get_installed()}
        langs = installed if langs is None else installed.intersection(langs)
        langs.discard("en_US")
        if not langs:
            return
        for xmlid, names in ACCOUNTING_GROUP_NAMES.items():
            group = self.env.ref(xmlid, raise_if_not_found=False)
            if not group:
                continue
            translations = {
                lang: names[lang] if lang in names else names["*"]
                for lang in langs
                if lang in names or "*" in names
            }
            if translations:
                group.sudo().update_field_translations("name", translations)
