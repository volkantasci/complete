# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, models
from odoo.exceptions import UserError


class AccountJournalPayroll(models.Model):
    _inherit = "account.journal"

    def unlink(self):
        for journal in self:
            linked = self.env["hr.payroll.structure"].search(
                [("journal_id", "=", journal.id)], limit=1
            )
            if linked:
                raise UserError(
                    _(
                        "Journal '%(journal)s' is still the salary journal of "
                        "pay structure '%(structure)s'; pick another journal "
                        "on that structure before deleting it.",
                        journal=journal.display_name,
                        structure=linked.display_name,
                    )
                )
        return super().unlink()
