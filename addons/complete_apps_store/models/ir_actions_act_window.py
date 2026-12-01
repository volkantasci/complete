# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models
from odoo.fields import Domain
from odoo.tools.safe_eval import safe_eval


def _merge_hide_to_buy_domain(domain_str):
    try:
        parsed = safe_eval(domain_str or "[]")
    except Exception:
        parsed = []
    if not isinstance(parsed, (list, tuple)):
        parsed = []
    parsed_list = list(parsed)
    if ("to_buy", "=", False) in parsed_list:
        return None
    if not parsed_list:
        return repr([("to_buy", "=", False)])
    merged = list(Domain(parsed_list) & Domain([("to_buy", "=", False)]))
    return repr(merged)


class IrActionsActWindow(models.Model):
    _inherit = "ir.actions.act_window"

    @api.model
    def _complete_ensure_apps_domain(self):
        apps_action = self.env.ref("base.open_module_tree", raise_if_not_found=False)
        if not apps_action:
            return
        updated = _merge_hide_to_buy_domain(apps_action.domain)
        if updated is not None:
            apps_action.sudo().with_context(_complete_skip_apps_domain=True).write(
                {"domain": updated}
            )

    def write(self, vals):
        res = super().write(vals)
        if "domain" in vals and not self.env.context.get("_complete_skip_apps_domain"):
            apps_action = self.env.ref("base.open_module_tree", raise_if_not_found=False)
            if apps_action and apps_action in self:
                updated = _merge_hide_to_buy_domain(apps_action.domain)
                if updated is not None:
                    apps_action.sudo().with_context(_complete_skip_apps_domain=True).write(
                        {"domain": updated}
                    )
        return res
