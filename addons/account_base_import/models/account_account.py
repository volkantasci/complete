# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models
from odoo.exceptions import UserError


class AccountAccount(models.Model):
    _inherit = "account.account"

    @api.model
    def load(self, fields, data):
        if "import_file" not in self.env.context:
            return super().load(fields, data)
        fields = list(fields)
        mapping_fields = {"code_mapping_ids/company_id", "code_mapping_ids/code"}
        present = mapping_fields & set(fields)
        if present and present != mapping_fields:
            missing = sorted(mapping_fields - present)
            raise UserError(
                self.env._(
                    "When importing account code mappings, provide both "
                    "'code_mapping_ids/company_id' and 'code_mapping_ids/code'. Missing: %s.",
                    ", ".join(missing),
                )
            )
        if "code" in fields and "id" not in fields and ".id" not in fields:
            code_index = fields.index("code")
            company = self.env.company
            codes = [str(row[code_index] or "").strip() for row in data]
            accounts = self.with_company(company).search(
                [
                    ("code", "in", [code for code in codes if code]),
                    ("company_ids", "in", company.ids),
                ]
            )
            account_ids_by_code = {}
            for account in accounts:
                account_ids_by_code.setdefault((account.code or "").strip(), account.id)
            augmented = []
            for row in data:
                row = list(row)
                code = str(row[code_index] or "").strip()
                row.append(str(account_ids_by_code[code]) if code in account_ids_by_code else "")
                augmented.append(row)
            fields.append(".id")
            data = augmented
        return super().load(fields, data)
