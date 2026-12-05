# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.addons.mail.tools.discuss import Store
from odoo.exceptions import AccessError

MOBILE_DIAL_MODES = (
    ("voip", "Call with Odoo Phone"),
    ("phone", "Call with phone's default app"),
    ("ask", "Always ask before calling"),
)

USER_VOIP_PREF_KEYS = (
    "voip_provider_id",
    "voip_username",
    "voip_secret",
    "should_call_from_another_device",
    "external_device_number",
    "how_to_call_on_mobile",
    "do_not_disturb_until_dt",
    "voip_ring_concurrent_calls",
)


class ResUsersSettings(models.Model):
    _inherit = "res.users.settings"

    voip_provider_id = fields.Many2one("voip.provider", string="Provider", ondelete="set null")
    voip_username = fields.Char(string="Username")
    voip_secret = fields.Char(string="Secret")
    should_call_from_another_device = fields.Boolean(string="Call via desk/mobile", default=False)
    external_device_number = fields.Char(
        string="External Device Number",
        help="Optional desk phone or mobile number bridged first when placing outgoing calls.",
    )
    how_to_call_on_mobile = fields.Selection(
        list(MOBILE_DIAL_MODES), string="On Mobile", required=True, default="ask"
    )
    do_not_disturb_until_dt = fields.Datetime(string="Do Not Disturb Until")
    voip_ring_concurrent_calls = fields.Boolean(
        string="Ring Concurrent Calls",
        default=False,
        help="Allow incoming calls to ring while you are already on an active call.",
    )

    def _assert_demo_provider_allowed(self, prov_id):
        if not prov_id or self.env.su:
            return
        prov = self.env["voip.provider"].sudo().browse(prov_id)
        if (
            prov.exists()
            and prov.mode == "demo"
            and not self.env.user.has_group("voip.group_voip_admin")
        ):
            raise AccessError(_("Only Phone Administrators can select a Demo-mode VoIP provider."))

    @api.model_create_multi
    def create(self, vals_list):
        for item in vals_list:
            if item.get("voip_provider_id"):
                self._assert_demo_provider_allowed(item["voip_provider_id"])
            if "external_device_number" in item and "should_call_from_another_device" not in item:
                item["should_call_from_another_device"] = bool(item.get("external_device_number"))
        return super().create(vals_list)

    def write(self, vals):
        if vals.get("voip_provider_id"):
            self._assert_demo_provider_allowed(vals["voip_provider_id"])
        patched = dict(vals)
        if "external_device_number" in patched and "should_call_from_another_device" not in patched:
            patched["should_call_from_another_device"] = bool(
                (patched.get("external_device_number") or "").strip()
            )
        result = super().write(patched)
        watched = {"voip_provider_id", "voip_username", "voip_secret", "do_not_disturb_until_dt"}
        if watched.intersection(patched):
            for rec in self:
                if rec.user_id and rec.user_id.partner_id:
                    rec.user_id.partner_id._bus_send("voip.config/updated", {})
        return result

    def _store_settings_fields(self, res: Store.FieldList):
        super()._store_settings_fields(res)
        res.extend(
            [
                "how_to_call_on_mobile",
                "should_call_from_another_device",
                "external_device_number",
                "do_not_disturb_until_dt",
                "voip_ring_concurrent_calls",
            ]
        )


class ResUsers(models.Model):
    _inherit = "res.users"

    has_active_call = fields.Boolean(string="On a Call", default=False)
    last_seen_phone_call = fields.Many2one(
        "voip.call", string="Last Seen Call", ondelete="set null"
    )

    voip_provider_id = fields.Many2one(
        "voip.provider",
        string="Provider",
        compute="_compute_voip_prefs",
        inverse="_inverse_voip_provider_id",
        domain=lambda self: (
            [] if self.env.user.has_group("voip.group_voip_admin") else [("mode", "=", "prod")]
        ),
    )
    voip_username = fields.Char(
        string="Username", compute="_compute_voip_prefs", inverse="_inverse_voip_username"
    )
    voip_secret = fields.Char(
        string="Secret", compute="_compute_voip_secret", inverse="_inverse_voip_secret"
    )
    should_call_from_another_device = fields.Boolean(
        string="Use Another Device",
        compute="_compute_voip_prefs",
        inverse="_inverse_should_call_from_another_device",
    )
    external_device_number = fields.Char(
        string="External Device Number",
        compute="_compute_voip_prefs",
        inverse="_inverse_external_device_number",
    )
    how_to_call_on_mobile = fields.Selection(
        list(MOBILE_DIAL_MODES),
        string="On Mobile",
        compute="_compute_voip_prefs",
        inverse="_inverse_how_to_call_on_mobile",
    )
    do_not_disturb_until_dt = fields.Datetime(
        string="Do Not Disturb Until",
        compute="_compute_voip_prefs",
        inverse="_inverse_do_not_disturb_until_dt",
    )
    voip_ring_concurrent_calls = fields.Boolean(
        string="Ring Concurrent Calls",
        compute="_compute_voip_prefs",
        inverse="_inverse_voip_ring_concurrent_calls",
    )

    @property
    def SELF_READABLE_FIELDS(self):
        return [
            *super().SELF_READABLE_FIELDS,
            *USER_VOIP_PREF_KEYS,
            "has_active_call",
            "last_seen_phone_call",
        ]

    @property
    def SELF_WRITEABLE_FIELDS(self):
        return [*super().SELF_WRITEABLE_FIELDS, *USER_VOIP_PREF_KEYS]

    def _fetch_voip_settings_map(self):
        rows = self.env["res.users.settings"].sudo().search([("user_id", "in", self.ids)])
        return {row.user_id.id: row for row in rows}

    def _save_voip_setting(self, field_name, value):
        self.ensure_one()
        setting = self.env["res.users.settings"].sudo()._find_or_create_for_user(self)
        setting.write({field_name: value})

    def _compute_voip_prefs(self):
        by_uid = self._fetch_voip_settings_map()
        for usr in self:
            cfg = by_uid.get(usr.id)
            usr.voip_provider_id = cfg.voip_provider_id if cfg else False
            usr.voip_username = cfg.voip_username if cfg else False
            usr.should_call_from_another_device = (
                cfg.should_call_from_another_device if cfg else False
            )
            usr.external_device_number = cfg.external_device_number if cfg else False
            usr.how_to_call_on_mobile = (cfg.how_to_call_on_mobile if cfg else False) or "ask"
            usr.do_not_disturb_until_dt = cfg.do_not_disturb_until_dt if cfg else False
            usr.voip_ring_concurrent_calls = cfg.voip_ring_concurrent_calls if cfg else False

    def _compute_voip_secret(self):
        by_uid = self._fetch_voip_settings_map()
        for usr in self:
            allowed = self.env.su or usr == self.env.user or usr.has_access("write")
            cfg = by_uid.get(usr.id)
            usr.voip_secret = cfg.voip_secret if (allowed and cfg) else False

    def _inverse_voip_provider_id(self):
        for usr in self:
            prov_id = usr.voip_provider_id.id or False
            if prov_id and not self.env.su:
                self.env["res.users.settings"]._assert_demo_provider_allowed(prov_id)
            usr._save_voip_setting("voip_provider_id", prov_id)

    def _inverse_voip_username(self):
        for usr in self:
            usr._save_voip_setting("voip_username", usr.voip_username or False)

    def _inverse_voip_secret(self):
        for usr in self:
            usr._save_voip_setting("voip_secret", usr.voip_secret or False)

    def _inverse_should_call_from_another_device(self):
        for usr in self:
            usr._save_voip_setting(
                "should_call_from_another_device", bool(usr.should_call_from_another_device)
            )

    def _inverse_external_device_number(self):
        for usr in self:
            ext_num = (usr.external_device_number or "").strip() or False
            setting = self.env["res.users.settings"].sudo()._find_or_create_for_user(usr)
            setting.write(
                {
                    "external_device_number": ext_num,
                    "should_call_from_another_device": bool(ext_num),
                }
            )

    def _inverse_how_to_call_on_mobile(self):
        for usr in self:
            usr._save_voip_setting("how_to_call_on_mobile", usr.how_to_call_on_mobile or "ask")

    def _inverse_do_not_disturb_until_dt(self):
        for usr in self:
            usr._save_voip_setting("do_not_disturb_until_dt", usr.do_not_disturb_until_dt or False)

    def _inverse_voip_ring_concurrent_calls(self):
        for usr in self:
            usr._save_voip_setting(
                "voip_ring_concurrent_calls", bool(usr.voip_ring_concurrent_calls)
            )

    def _get_missed_calls_count(self):
        self.ensure_one()
        crit = [("user_id", "=", self.id), ("direction", "=", "incoming"), ("state", "=", "missed")]
        if self.last_seen_phone_call:
            crit.append(("id", ">", self.last_seen_phone_call.id))
        return self.env["voip.call"].sudo().search_count(crit)

    def _sync_voip_active_call_presence(self):
        now_dt = fields.Datetime.now()
        ring_floor = now_dt - timedelta(minutes=5)
        talk_floor = now_dt - timedelta(hours=4)
        CallModel = self.env["voip.call"].sudo()
        for usr in self.sudo():
            busy = bool(
                CallModel.search_count(
                    [
                        ("user_id", "=", usr.id),
                        "|",
                        "&",
                        "&",
                        ("direction", "=", "outgoing"),
                        ("state", "=", "calling"),
                        ("create_date", ">=", ring_floor),
                        "&",
                        ("state", "=", "ongoing"),
                        "|",
                        "&",
                        ("start_date", "!=", False),
                        ("start_date", ">=", talk_floor),
                        "&",
                        ("start_date", "=", False),
                        ("create_date", ">=", talk_floor),
                    ],
                    limit=1,
                )
            )
            if usr.has_active_call != busy:
                usr.write({"has_active_call": busy})
                if usr.partner_id:
                    usr.partner_id._bus_send(
                        "mail.record/insert",
                        {"res.users": [{"id": usr.id, "has_active_call": busy}]},
                    )

    def _get_voip_config(self):
        self.ensure_one()
        u_sudo = self.sudo()
        prov = u_sudo.voip_provider_id
        call_type = self.env["voip.activity.mixin"]._voip_ensure_phonecall_activity_type()
        latest = (
            self.env["voip.call"]
            .sudo()
            .search(
                [("user_id", "=", u_sudo.id), ("country_id", "!=", False)],
                order="create_date desc, id desc",
                limit=1,
            )
        )
        ctry = latest.country_id or u_sudo.company_id.country_id
        return {
            "callActivityTypeId": call_type.id if call_type else False,
            "mode": prov.mode if prov else False,
            "providerId": prov.id if prov else False,
            "providerName": prov.name if prov else "",
            "missedCalls": u_sudo._get_missed_calls_count(),
            "pbxAddress": prov.pbx_ip if prov else "",
            "webSocketUrl": prov.ws_server if prov else "",
            "recordingPolicy": prov.recording_policy if prov else "disabled",
            "voicemailCode": prov.voicemail_code or "" if prov else "",
            "username": u_sudo.voip_username or "",
            "hasSecret": bool(u_sudo.voip_secret),
            "secret": u_sudo.voip_secret or "" if self == self.env.user else "",
            "externalDeviceNumber": u_sudo.external_device_number or "",
            "shouldCallFromAnotherDevice": bool(u_sudo.should_call_from_another_device),
            "howToCallOnMobile": u_sudo.how_to_call_on_mobile or "ask",
            "doNotDisturbUntilDt": fields.Datetime.to_string(u_sudo.do_not_disturb_until_dt)
            if u_sudo.do_not_disturb_until_dt
            else False,
            "ringConcurrentCalls": bool(u_sudo.voip_ring_concurrent_calls),
            "isVoipOfficer": u_sudo.has_group("voip.group_voip_officer"),
            "isVoipAdmin": u_sudo.has_group("voip.group_voip_admin"),
            "defaultCountry": ctry._store_voip_fields()[0] if ctry else False,
        }

    @api.model
    def get_current_voip_config(self):
        return self.env.user._get_voip_config()

    @api.model
    def reset_last_seen_phone_call(self):
        usr = self.env.user.sudo()
        top_call = (
            self.env["voip.call"]
            .sudo()
            .search([("user_id", "=", usr.id)], order="id desc", limit=1)
        )
        if top_call and usr.last_seen_phone_call != top_call:
            usr.write({"last_seen_phone_call": top_call.id})
        return {"missedCalls": 0}
