# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    followup_auto_reminder = fields.Boolean(
        string="Automatic Payment Reminders",
        help="Run the company credit control policy once a day, create the reminders "
             "and send the ready emails.",
    )


class IrCron(models.Model):
    _inherit = "ir.cron"

    @api.model
    def _cron_followup_run_credit_control(self):
        """Create one OCA credit control run per company for today, run it, and send
        the emails of the lines that are ready. The OCA engine itself prevents
        duplicate lines per move line and level, so a second call on the same day
        does not duplicate reminders."""
        today = fields.Date.context_today(self)
        companies = self.env["res.company"].search([])
        runs = self.env["credit.control.run"]
        for company in companies:
            if not company.followup_auto_reminder or not company.credit_policy_id:
                continue
            existing = self.env["credit.control.run"].search(
                [
                    ("company_id", "=", company.id),
                    ("date", "=", today),
                    ("state", "=", "done"),
                ],
                limit=1,
            )
            if existing:
                runs |= existing
                continue
            run = (
                self.env["credit.control.run"]
                .with_company(company)
                .create(
                    {
                        "date": today,
                        "company_id": company.id,
                        "policy_ids": [(6, 0, company.credit_policy_id.ids)],
                    }
                )
            )
            run.generate_credit_lines()
            run.set_to_ready_lines()
            run.run_channel_action()
            runs |= run
        return runs.ids
