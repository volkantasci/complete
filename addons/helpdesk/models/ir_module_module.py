# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models
from odoo.tools import SQL

BRIDGE_MODULE_TEAM_FLAGS = {
    "website_helpdesk": ("use_website_helpdesk_form",),
    "website_helpdesk_livechat": ("use_website_helpdesk_livechat",),
    "website_helpdesk_knowledge": ("use_website_helpdesk_knowledge",),
    "website_helpdesk_forum": ("use_website_helpdesk_forum",),
    "website_helpdesk_slides": ("use_website_helpdesk_slides",),
    "helpdesk_timesheet": ("use_helpdesk_timesheet",),
    "helpdesk_sale_timesheet": ("use_helpdesk_sale_timesheet",),
    "helpdesk_account": ("use_credit_notes",),
    "helpdesk_sale_loyalty": ("use_coupons", "use_giftcards"),
    "helpdesk_fsm": ("use_fsm",),
    "helpdesk_stock": ("use_product_returns", "use_product_replacements"),
    "helpdesk_repair": ("use_product_repairs",),
    "helpdesk_twitter": ("use_twitter",),
}


class IrModuleModule(models.Model):
    _inherit = "ir.module.module"

    def module_uninstall(self):
        cols_to_reset = set()
        for mod in self:
            cols_to_reset.update(BRIDGE_MODULE_TEAM_FLAGS.get(mod.name, ()))
        res = super().module_uninstall()
        if cols_to_reset and "helpdesk.team" in self.env:
            team_fields = self.env["helpdesk.team"]._fields
            valid_cols = [col for col in sorted(cols_to_reset) if col in team_fields]
            if valid_cols:
                assignments = SQL(", ").join(
                    SQL("%s = FALSE", SQL.identifier(col)) for col in valid_cols
                )
                self.env.cr.execute(SQL("UPDATE helpdesk_team SET %s", assignments))
        return res
