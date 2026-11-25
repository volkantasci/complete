# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
from odoo import api, models

# The names security/res_groups.xml gives to the account groups, in the
# languages that need more than the English name written there: Turkish, from
# docs/modules/accounting-terms-tr.md. Other languages keep core's translations
# of the groups, so that no language loses a name it had.
ACCOUNTING_GROUP_NAMES = {
    "account.group_account_readonly": {"tr_TR": "Denetçi"},
    "account.group_account_basic": {"tr_TR": "Faturalama ve Banka Yevmiyeleri"},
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
            translations = {lang: names[lang] for lang in langs if lang in names}
            if translations:
                group.sudo().update_field_translations("name", translations)
