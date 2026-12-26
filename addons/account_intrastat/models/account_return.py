# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models
from odoo.exceptions import AccessError


class AccountReturnType(
    models.Model,
):
    _inherit = "account.return.type"

    is_intrastat_return_type = fields.Boolean("Intrastat Return", default=False)


class AccountReturn(
    models.Model,
):
    _inherit = "account.return"

    is_intrastat_return = fields.Boolean(
        related="type_id.is_intrastat_return_type",
        store=True,
        readonly=True,
    )

    def refresh_checks(self):
        result = super().refresh_checks()
        self.filtered("is_intrastat_return")._check_suite_common_intrastat_goods()
        return result

    def _check_suite_common_intrastat_goods(self):
        handler = self.env["account.intrastat.report.handler"]
        check_env = self.env["account.return.check"]
        for return_rec in self:
            company_ids = return_rec.company_ids.ids or [return_rec.company_id.id]
            options = {
                "company_ids": company_ids,
                "main_company_id": return_rec.company_id.id,
                "date": {
                    "date_from": fields.Date.to_string(return_rec.date_from),
                    "date_to": fields.Date.to_string(return_rec.date_to),
                },
                "all_entries": False,
                "intrastat_type": ["arrival", "dispatch"],
                "intrastat_extended": True,
                "intrastat_grouped": True,
                "intrastat_with_vat": False,
            }
            entries = handler._get_intrastat_entries(options, services=False)
            missing = {
                "intrastat_partners_without_vat": (
                    handler._missing_partner_ids(entries),
                    "res.partner",
                    self.env._("Some partners have no VAT number recorded."),
                    self.env._("Open affected partners"),
                ),
                "intrastat_missing_origin": (
                    handler._missing_origin_ids(entries),
                    "account.move.line",
                    self.env._("Some goods lines have no country of origin."),
                    self.env._("Open affected invoice lines"),
                ),
                "intrastat_missing_transport": (
                    handler._missing_transport_ids(entries),
                    "account.move",
                    self.env._("Some goods moves have no transport mode."),
                    self.env._("Open affected moves"),
                ),
                "intrastat_missing_weight": (
                    sorted(
                        {
                            e["product"].product_tmpl_id.id
                            for e in entries
                            if e["product"] and e["weight"] <= 0
                        }
                    ),
                    "product.template",
                    self.env._("Some goods products have no weight configured."),
                    self.env._("Review product weights"),
                ),
                "intrastat_missing_commodity": (
                    sorted(
                        {
                            e["product"].product_tmpl_id.id
                            for e in entries
                            if e["product"] and not e["code_matches"]
                        }
                    ),
                    "product.template",
                    self.env._("Some goods products have no matching commodity code."),
                    self.env._("Review commodity codes"),
                ),
            }
            for code, (ids, model, message, name) in missing.items():
                action = {
                    "type": "ir.actions.act_window",
                    "name": name,
                    "res_model": model,
                    "view_mode": "list,form",
                    "views": [(False, "list"), (False, "form")],
                    "domain": [("id", "in", ids)],
                }
                vals = {
                    "name": name,
                    "type": "check",
                    "message": message,
                    "records_count": len(ids),
                    "records_model": model,
                    "action": action,
                }
                check = return_rec.check_ids.filtered(lambda c, code=code: c.code == code)[:1]
                if check:
                    check.write(vals)
                else:
                    check_env.create({"return_id": return_rec.id, "code": code, **vals})
        return True

    def action_reset_2_states(
        self,
    ):
        if not self.env.user.has_group("account.group_account_manager"):
            raise AccessError(
                self.env._("Only an Accounting Manager may reset an Intrastat return.")
            )
        for return_rec in self:
            if hasattr(return_rec, "_assert_main_company_active"):
                return_rec._assert_main_company_active()
            draft_moves = return_rec.closing_move_ids.filtered(lambda m: m.state == "draft")
            if draft_moves:
                draft_moves.unlink()
            return_rec.write({"state": "new", "date_submission": False})
            return_rec.message_post(
                body=self.env._("Intrastat return reset to New by Accounting Manager.")
            )
        return True
