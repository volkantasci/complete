# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import RedirectWarning, ValidationError


class VoipProvider(models.Model):
    _name = "voip.provider"
    _description = "VoIP Provider"
    _order = "sequence, id"

    name = fields.Char("Name", required=True)
    sequence = fields.Integer("Sequence", default=10)
    company_id = fields.Many2one("res.company", string="Company", index=True)
    ws_server = fields.Char(
        "WebSocket",
        groups="base.group_system",
        help="Secure WebSocket signaling URL (for example wss://pbx.example.com:8089/ws).",
    )
    pbx_ip = fields.Char(
        "PBX Server IP",
        groups="base.group_system",
        help="SIP domain or hostname used to build caller and callee SIP URIs.",
    )
    mode = fields.Selection(
        [("demo", "Demo"), ("prod", "Production")],
        string="VoIP Environment",
        required=True,
        default="demo",
        help="Run simulated calls in Demo mode or connect to a SIP/WebRTC server in Production.",
    )
    recording_enabled = fields.Boolean(
        "Enable Call Recording",
        default=False,
        help="Allow audio capture during VoIP calls. Production recording needs cloud storage.",
    )
    recording_policy_option = fields.Selection(
        [
            ("always", "Record every call automatically (users cannot disable it)"),
            ("user", "Allow users to start and stop recording"),
        ],
        string="Recording Rule",
        required=True,
        default="always",
    )
    recording_policy = fields.Selection(
        [("always", "Force for all users"), ("user", "Let users decide"), ("disabled", "Disabled")],
        string="Call Recording",
        compute="_compute_recording_policy",
        inverse="_inverse_recording_policy",
    )
    voicemail_code = fields.Char(
        "Mailbox Code",
        help="Short code dialed when a user long-presses key 1 on the softphone keypad.",
    )
    cloud_storage_provider = fields.Char(
        "Cloud Storage Provider", compute="_compute_cloud_storage_provider"
    )

    @api.depends_context("uid")
    def _compute_cloud_storage_provider(self):
        provider_val = (
            self.env["ir.config_parameter"].sudo().get_str("cloud_storage_provider") or ""
        )
        for rec in self:
            rec.cloud_storage_provider = provider_val

    @api.depends("recording_enabled", "recording_policy_option", "mode", "cloud_storage_provider")
    def _compute_recording_policy(self):
        for rec in self:
            if not rec.recording_enabled:
                rec.recording_policy = "disabled"
            elif rec.mode == "prod" and not rec.cloud_storage_provider:
                rec.recording_policy = "disabled"
            else:
                rec.recording_policy = rec.recording_policy_option or "always"

    def _inverse_recording_policy(self):
        for rec in self:
            if rec.recording_policy == "disabled":
                rec.recording_enabled = False
            else:
                rec.recording_enabled = True
                rec.recording_policy_option = rec.recording_policy

    @api.constrains("mode", "ws_server", "pbx_ip")
    def _check_production_server_fields(self):
        for rec in self:
            if rec.mode == "prod" and (
                not (rec.ws_server or "").strip() or not (rec.pbx_ip or "").strip()
            ):
                raise ValidationError(
                    _("Production VoIP providers require both a WebSocket URL and a PBX Server IP.")
                )

    @api.constrains("recording_enabled", "mode")
    def _check_production_recording_cloud_storage(self):
        ICP = self.env["ir.config_parameter"].sudo()
        cloud_provider = ICP.get_str("cloud_storage_provider") or ""
        for rec in self:
            if rec.mode == "prod" and rec.recording_enabled and not cloud_provider:
                cloud_mod = (
                    self.env["ir.module.module"]
                    .sudo()
                    .search([("name", "=", "cloud_storage")], limit=1)
                )
                if cloud_mod and cloud_mod.state != "installed":
                    action = self.env.ref("base.open_module_tree").sudo().read()[0]
                    action["domain"] = [("name", "ilike", "cloud_storage")]
                    raise RedirectWarning(
                        _(
                            "Production call recording requires the Cloud Storage module to be "
                            "installed before recording can be enabled."
                        ),
                        action,
                        _("Install Cloud Storage"),
                    )
                settings_action = (
                    self.env.ref("base_setup.action_general_configuration").sudo().read()[0]
                )
                raise RedirectWarning(
                    _(
                        "Production call recording requires a configured Cloud Storage provider "
                        "in General Settings before recording can be enabled."
                    ),
                    settings_action,
                    _("Open General Settings"),
                )
