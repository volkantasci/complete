# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class MarketingCampaignTest(models.TransientModel):
    _name = "marketing.campaign.test"
    _description = "Launch Marketing Campaign Test"

    @api.model
    def _selection_target_model(self) -> list[tuple[str, str]]:
        target_models = self.env["ir.model"].sudo().search([
            ("is_mail_thread", "=", True),
            ("model", "!=", "mail.blacklist"),
        ])
        return [(rec.model, rec.name) for rec in target_models]

    campaign_id = fields.Many2one(
        comodel_name="marketing.campaign",
        string="Campaign",
        required=True,
        ondelete="cascade",
    )
    model_id = fields.Many2one(
        comodel_name="ir.model",
        string="Target Model",
        related="campaign_id.model_id",
        readonly=True,
    )
    model_name = fields.Char(
        string="Model Name",
        related="campaign_id.model_id.model",
        readonly=True,
    )
    res_id = fields.Integer(string="Record ID", index=True)
    resource_ref = fields.Reference(
        string="Record",
        selection="_selection_target_model",
        compute="_compute_resource_ref",
        inverse="_inverse_resource_ref",
    )

    @api.model
    def default_get(self, fields_list: list[str]) -> dict:
        defaults = super().default_get(fields_list)
        camp_id = defaults.get("campaign_id") or self.env.context.get("active_id")
        if camp_id and "campaign_id" in fields_list and not defaults.get("campaign_id"):
            defaults["campaign_id"] = camp_id
        if camp_id and not defaults.get("res_id"):
            camp = self.env["marketing.campaign"].browse(camp_id)
            if camp.exists() and camp.model_name and camp.model_name in self.env:
                first_rec = self.env[camp.model_name].search([], limit=1)
                if first_rec:
                    defaults["res_id"] = first_rec.id
        return defaults

    @api.depends("model_name", "res_id")
    def _compute_resource_ref(self) -> None:
        for wiz in self:
            if wiz.model_name and wiz.model_name in self.env and wiz.res_id:
                rec = self.env[wiz.model_name].browse(wiz.res_id)
                wiz.resource_ref = f"{wiz.model_name},{rec.id}" if rec.exists() else False
            else:
                wiz.resource_ref = False

    def _inverse_resource_ref(self) -> None:
        for wiz in self:
            if wiz.resource_ref:
                wiz.res_id = wiz.resource_ref.id

    def action_launch_test(self) -> dict:
        """Close any prior running test for the same record and open a new test trace flow."""
        self.ensure_one()
        campaign = self.campaign_id
        if not campaign.marketing_activity_ids:
            raise ValidationError(
                self.env._("Add at least one workflow step before launching a test.")
            )
        if not self.res_id:
            raise ValidationError(self.env._("Select a record to run the test against."))

        previous = self.env["marketing.participant"].search([
            ("campaign_id", "=", campaign.id),
            ("model_name", "=", campaign.model_name),
            ("res_id", "=", self.res_id),
            ("is_test", "=", True),
            ("state", "=", "running"),
        ])
        if previous:
            previous.action_set_completed(
                trace_message=self.env._("Superseded by a newer test run for this record.")
            )

        participant = campaign._enroll_record_ids([self.res_id], is_test=True)[:1]
        form_view = self.env.ref("marketing_automation.marketing_participant_view_form")
        return {
            "type": "ir.actions.act_window",
            "name": participant.display_name,
            "res_model": "marketing.participant",
            "res_id": participant.id,
            "view_mode": "form",
            "views": [(form_view.id, "form")],
            "target": "current",
        }
