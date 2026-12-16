# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, models
from odoo.exceptions import UserError


class AccountJournalPayroll(models.Model):
    _inherit = "account.journal"

    def unlink(self):
        for journal in self:
            structure = self.env["hr.payroll.structure"].search(
                [("journal_id", "=", journal.id)], limit=1
            )
            if structure:
                raise UserError(_(
                    "You cannot delete the journal '%(journal)s' because "
                    "the pay structure '%(structure)s' still uses it. Set "
                    "another salary journal on the structure first.",
                    journal=journal.display_name,
                    structure=structure.display_name,
                ))
        return super().unlink()
