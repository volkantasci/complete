# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import uuid

from odoo import _, api, fields, models, tools
from odoo.exceptions import ValidationError
from odoo.tools.misc import hmac as odoo_hmac


class FrontdeskStation(models.Model):
    _name = "frontdesk.frontdesk"
    _description = "Frontdesk Station"
    _inherit = ["mail.thread", "hr.mixin"]
    _order = "is_favorite desc, id"

    _auto_checkout_non_negative = models.Constraint(
        "CHECK(auto_checkout_hours >= 0.0)",
        "Auto-Checkout duration must be zero or positive.",
    )

    name = fields.Char(string="Frontdesk Name", required=True, tracking=True)
    active = fields.Boolean(default=True)
    is_favorite = fields.Boolean(string="Favorite", default=False)
    responsible_ids = fields.Many2many(
        "res.users",
        string="Responsibles",
        required=True,
        default=lambda self: self.env.user,
        domain=[("share", "=", False)],
    )
    host_ids = fields.Many2many(
        "hr.employee",
        string="Hosts",
        check_company=True,
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
    )
    theme = fields.Selection(
        [("light", "Light"), ("dark", "Dark")],
        string="Theme",
        default="light",
        required=True,
    )
    image = fields.Image(string="Background Image", max_width=1920, max_height=1080)
    host_selection = fields.Boolean(
        string="Host Selection",
        default=True,
        groups="frontdesk.frontdesk_group_user",
    )
    authenticate_guest = fields.Boolean(
        string="Guest Details",
        default=True,
        groups="frontdesk.frontdesk_group_user",
    )
    ask_phone = fields.Boolean(string="Phone", default=True)
    ask_email = fields.Boolean(string="Email", default=False)
    ask_company = fields.Boolean(string="Visitor Company", default=False)
    notify_email = fields.Boolean(
        string="Notify by Email",
        default=False,
        groups="frontdesk.frontdesk_group_user",
    )
    notify_discuss = fields.Boolean(
        string="Notify by Discuss",
        default=True,
        groups="frontdesk.frontdesk_group_user",
    )
    mail_template_id = fields.Many2one(
        "mail.template",
        string="Email Template",
        domain=[("model", "=", "frontdesk.visitor")],
        ondelete="restrict",
        default=lambda self: self.env.ref(
            "frontdesk.frontdesk_visitor_mail_template", raise_if_not_found=False
        ),
        groups="frontdesk.frontdesk_group_user",
    )
    self_check_in = fields.Boolean(
        string="Self Check-In",
        default=False,
        groups="frontdesk.frontdesk_group_user",
    )
    auto_checkout_hours = fields.Float(
        string="Auto-Checkout",
        default=0.0,
    )
    description = fields.Html(
        string="Side Message",
        groups="frontdesk.frontdesk_group_user",
    )
    privacy_notice = fields.Text(string="Privacy Notice")
    privacy_notice_details = fields.Text(string="Privacy Notice Details")
    access_token = fields.Char(
        string="Security Token",
        default=lambda self: str(uuid.uuid4()),
        required=True,
        copy=False,
        readonly=True,
    )
    kiosk_url = fields.Char(
        string="Kiosk URL",
        compute="_calc_kiosk_url",
        groups="frontdesk.frontdesk_group_user",
    )
    visitor_ids = fields.One2many(
        "frontdesk.visitor",
        "station_id",
        string="Visitors",
    )
    guest_on_site = fields.Integer(
        string="Guests On Site",
        compute="_calc_occupancy_stats",
    )
    latest_check_in = fields.Char(
        string="Last Check-In",
        compute="_calc_occupancy_stats",
    )

    @api.constrains("notify_email", "host_ids")
    def _validate_host_emails(self):
        for station in self:
            if not station.notify_email or not station.host_ids:
                continue
            bad_hosts = []
            for host in station.host_ids:
                email = (host.work_email or "").strip()
                if not email or not tools.single_email_re.match(email):
                    bad_hosts.append(host.name)
            if bad_hosts:
                raise ValidationError(
                    _(
                        "Email notifications require a valid work email for every selected host. "
                        "Please update: %(hosts)s",
                        hosts=", ".join(bad_hosts),
                    )
                )

    @api.constrains("auto_checkout_hours")
    def _validate_auto_checkout(self):
        for station in self:
            if station.auto_checkout_hours < 0.0:
                raise ValidationError(_("Auto-Checkout duration cannot be negative."))

    def _ensure_public_user_company(self):
        public_user = self.env.ref("base.public_user", raise_if_not_found=False)
        if not public_user:
            return
        missing = self.mapped("company_id") - public_user.sudo().company_ids
        if missing:
            public_user.sudo().write({"company_ids": [(4, cid) for cid in missing.ids]})

    @api.onchange("company_id")
    def _onchange_company_sync_public(self):
        if self.company_id:
            self._ensure_public_user_company()

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._ensure_public_user_company()
        return records

    def write(self, vals):
        res = super().write(vals)
        if "company_id" in vals:
            self._ensure_public_user_company()
        return res

    @api.depends("access_token")
    def _calc_kiosk_url(self):
        for station in self:
            if station.id and station.access_token:
                base = station.get_base_url().rstrip("/")
                station.kiosk_url = f"{base}/kiosk/{station.id}/{station.access_token}"
            else:
                station.kiosk_url = ""

    @api.depends("visitor_ids.state", "visitor_ids.check_in")
    def _calc_occupancy_stats(self):
        now = fields.Datetime.now()
        for station in self:
            checked_in = station.visitor_ids.filtered(lambda v: v.state == "checked_in")
            station.guest_on_site = len(checked_in)
            if not checked_in:
                station.latest_check_in = False
                continue
            latest_dt = max(
                (v.check_in for v in checked_in if v.check_in),
                default=None,
            )
            if not latest_dt:
                station.latest_check_in = False
                continue
            elapsed = max(0, int((now - latest_dt).total_seconds()))
            if elapsed < 3600:
                mins = max(1, elapsed // 60)
                station.latest_check_in = (
                    _("1 minute ago") if mins == 1 else _("%(count)s minutes ago", count=mins)
                )
            else:
                hours = elapsed // 3600
                station.latest_check_in = (
                    _("1 hour ago") if hours == 1 else _("%(count)s hours ago", count=hours)
                )

    def get_kiosk_url(self):
        self.ensure_one()
        return self.kiosk_url

    def action_open_kiosk(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_url",
            "url": self.kiosk_url,
            "target": "new",
        }

    def install_kiosk(self):
        self.ensure_one()
        return {
            "type": "ir.actions.client",
            "tag": "install_kiosk_pwa",
            "name": _("Install Kiosk"),
            "target": "new",
            "res_model": "frontdesk.frontdesk",
            "context": {
                "active_id": self.id,
                "app_id": "frontdesk",
            },
        }

    def action_open_visitors(self):
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("frontdesk.action_frontdesk_visitor")
        action["domain"] = [("station_id", "=", self.id)]
        action["context"] = {
            "default_station_id": self.id,
            "search_default_filter_checked_in": 1,
        }
        return action

    def _get_tmp_code(self, target_date=None):
        self.ensure_one()
        day = target_date or fields.Date.today()
        return odoo_hmac(self.env(su=True), "kiosk-mobile", f"{self.id}-{day.isoformat()}")

    def _get_frontdesk_field(self):
        return [
            "id",
            "name",
            "theme",
            "host_selection",
            "authenticate_guest",
            "ask_phone",
            "ask_email",
            "ask_company",
            "self_check_in",
            "description",
            "privacy_notice",
            "privacy_notice_details",
        ]

    def _get_frontdesk_data(self):
        self.ensure_one()
        station_sudo = self.sudo()
        langs = self.env["res.lang"].sudo().get_installed()
        station_vals = station_sudo.read(self._get_frontdesk_field())[0]
        station_vals["has_image"] = bool(station_sudo.image)
        station_vals["side_message_has_content"] = bool(
            tools.html2plaintext(station_sudo.description or "").strip()
        )
        return {
            "station": station_vals,
            "company": {
                "id": station_sudo.company_id.id,
                "name": station_sudo.company_id.name,
            },
            "langs": [{"code": code, "name": name} for code, name in langs],
            "current_lang": self.env.lang or "en_US",
        }
