# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import re

from odoo import api, models
from odoo import fields as odoo_fields
from odoo.exceptions import UserError


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    def _get_import_journal(self, key, company):
        Journal = self.env["account.journal"].with_company(company)
        key = (key or "").strip()
        if key.isdigit():
            journal = Journal.browse(int(key)).exists()
            if journal and journal.company_id == company:
                return journal
        if key:
            journal = Journal.search(
                [
                    ("company_id", "=", company.id),
                    "|",
                    ("name", "=ilike", key),
                    ("code", "=ilike", key),
                ],
                limit=1,
            )
            if journal:
                return journal
        name = key or self.env._("Import Journal")
        base_code = re.sub(r"[^A-Za-z0-9]", "", key).upper()[:5] or "IMP"
        code = base_code
        counter = 1
        while Journal.search_count([("company_id", "=", company.id), ("code", "=", code)]):
            code = f"{base_code[:4]}{counter}"[:5]
            counter += 1
        return Journal.create(
            {
                "name": name,
                "code": code,
                "type": "general",
                "company_id": company.id,
            }
        )

    @api.model
    def load(self, fields, data):
        if "import_file" not in self.env.context:
            return super().load(fields, data)
        fields = list(fields)
        required = ["journal_id", "move_id", "date"]
        missing = [name for name in required if name not in fields]
        if missing:
            raise UserError(
                self.env._(
                    "Journal items import requires the following columns: %s.",
                    ", ".join(missing),
                )
            )
        if not data:
            return super().load(fields, data)
        idx_date = fields.index("date")
        idx_journal = fields.index("journal_id")
        idx_move = fields.index("move_id")
        company = self.env.company
        journal_cache = {}
        journal_keys = []
        for row in data:
            key = str(row[idx_journal] or "").strip()
            if key not in journal_cache:
                journal_cache[key] = self._get_import_journal(key, company)
            journal_keys.append(key)
        move_map = {}
        for row in data:
            move_key = str(row[idx_move] or "").strip() or "Imported Entry"
            if move_key in move_map:
                continue
            raw_date = row[idx_date]
            try:
                move_date = (
                    odoo_fields.Date.to_date(raw_date)
                    if raw_date
                    else odoo_fields.Date.context_today(self)
                )
            except ValueError as exc:
                raise UserError(
                    self.env._("Invalid date '%s' on imported journal items.", raw_date)
                ) from exc
            journal = journal_cache.get(str(row[idx_journal] or "").strip())
            move_map[move_key] = (
                self.env["account.move"]
                .with_company(company)
                .create(
                    {
                        "move_type": "entry",
                        "journal_id": journal.id,
                        "date": move_date,
                        "ref": move_key,
                    }
                )
            )
        journals = {journal.id: journal for journal in journal_cache.values()}
        for move in move_map.values():
            journals[move.journal_id.id] = move.journal_id
        saved_regex = {journal.id: journal.sequence_override_regex for journal in journals.values()}
        try:
            for journal in journals.values():
                journal.sudo().write({"sequence_override_regex": ".*"})
            new_fields = list(fields)
            new_fields[idx_journal] = "journal_id/.id"
            new_fields[idx_move] = "move_id/.id"
            new_data = []
            for index, row in enumerate(data):
                row = list(row)
                journal = journal_cache[journal_keys[index]]
                move_key = str(row[idx_move] or "").strip() or "Imported Entry"
                row[idx_journal] = str(journal.id)
                row[idx_move] = str(move_map[move_key].id)
                new_data.append(row)
            return super().load(new_fields, new_data)
        finally:
            for journal in journals.values():
                journal.sudo().write({"sequence_override_regex": saved_regex.get(journal.id)})
