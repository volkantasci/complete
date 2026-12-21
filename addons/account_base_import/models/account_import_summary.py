# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class AccountImportSummary(
    models.TransientModel,
):
    _name = "account.import.summary"
    _description = "Accounting Import Summary"

    import_summary_account_ids = fields.Many2many("account.account", string="Accounts")
    import_summary_journal_ids = fields.Many2many("account.journal", string="Journals")
    import_summary_move_ids = fields.Many2many("account.move", string="Moves")
    import_summary_partner_ids = fields.Many2many("res.partner", string="Contacts")
    import_summary_tax_ids = fields.Many2many("account.tax", string="Taxes")
    import_summary_len_accounts = fields.Char(compute="_compute_import_summary_labels")
    import_summary_len_journals = fields.Char(compute="_compute_import_summary_labels")
    import_summary_len_moves = fields.Char(compute="_compute_import_summary_labels")
    import_summary_len_partners = fields.Char(compute="_compute_import_summary_labels")
    import_summary_len_taxes = fields.Char(compute="_compute_import_summary_labels")
    import_summary_have_data = fields.Boolean(compute="_compute_import_summary_labels")

    @api.depends(
        "import_summary_account_ids",
        "import_summary_journal_ids",
        "import_summary_move_ids",
        "import_summary_partner_ids",
        "import_summary_tax_ids",
    )
    def _compute_import_summary_labels(self):
        for rec in self:
            rec.import_summary_len_accounts = self.env._(
                "%s accounts imported", len(rec.import_summary_account_ids)
            )
            rec.import_summary_len_journals = self.env._(
                "%s journals imported", len(rec.import_summary_journal_ids)
            )
            rec.import_summary_len_moves = self.env._(
                "%s moves imported", len(rec.import_summary_move_ids)
            )
            rec.import_summary_len_partners = self.env._(
                "%s partners imported", len(rec.import_summary_partner_ids)
            )
            rec.import_summary_len_taxes = self.env._(
                "%s taxes imported", len(rec.import_summary_tax_ids)
            )
            rec.import_summary_have_data = bool(
                rec.import_summary_account_ids
                or rec.import_summary_journal_ids
                or rec.import_summary_move_ids
                or rec.import_summary_partner_ids
                or rec.import_summary_tax_ids
            )

    def _open_records(self, name, model, records):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": name,
            "res_model": model,
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": [("id", "in", records.ids)],
        }

    def action_open_summary_view(
        self,
    ):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Import Summary"),
            'res_model': 'account.import.summary',
            "res_id": self.id,
            "view_mode": "form",
            "views": [(self.env.ref("account_base_import.account_import_summary_form").id, "form")],
        }

    def action_open_account_view(
        self,
    ):
        return self._open_records(
            self.env._("Imported Accounts"), "account.account", self.import_summary_account_ids
        )

    def action_open_journal_view(
        self,
    ):
        return self._open_records(
            self.env._("Imported Journals"), "account.journal", self.import_summary_journal_ids
        )

    def action_open_move_view(
        self,
    ):
        return self._open_records(
            self.env._("Imported Moves"), "account.move", self.import_summary_move_ids
        )

    def action_open_partner_view(self):
        return self._open_records(
            self.env._("Imported Contacts"), "res.partner", self.import_summary_partner_ids
        )

    def action_open_tax_view(
        self,
    ):
        return self._open_records(
            self.env._("Imported Taxes"), "account.tax", self.import_summary_tax_ids
        )
