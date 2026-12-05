# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from datetime import timedelta

import pytz
from markupsafe import Markup, escape
from odoo import _, api, fields, models


class FrontdeskVisitor(models.Model):
    _name = "frontdesk.visitor"
    _description = "Frontdesk Visitor"
    _inherit = ["mail.thread", "hr.mixin"]
    _order = "check_in, id"

    name = fields.Char(string="Name", required=True, tracking=True)
    active = fields.Boolean(default=True)
    phone = fields.Char(string="Phone")
    email = fields.Char(string="Email")
    company = fields.Char(string="Visitor Company")
    station_id = fields.Many2one(
        "frontdesk.frontdesk",
        string="Station",
        required=True,
        index=True,
        default=lambda self: self._default_station_id(),
    )
    station_host_ids = fields.Many2many(
        "hr.employee",
        related="station_id.host_ids",
        string="Station Hosts",
    )
    host_id = fields.Many2one(
        "hr.employee",
        string="Host Name",
        check_company=True,
        tracking=True,
    )
    check_in = fields.Datetime(
        string="Check In",
        default=fields.Datetime.now,
        copy=False,
    )
    check_out = fields.Datetime(
        string="Check Out",
        copy=False,
    )
    duration = fields.Float(
        string="Duration",
        compute="_calc_duration",
        store=True,
        default=1.0,
    )
    state = fields.Selection(
        [("checked_in", "Checked-In"), ("checked_out", "Checked-Out")],
        string="Status",
        default="checked_in",
        required=True,
        tracking=True,
    )
    auto_checkout_time = fields.Datetime(
        string="Auto-Checkout Time",
        compute="_calc_auto_checkout_time",
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
    )

    @api.model
    def _default_station_id(self):
        stations = self.env["frontdesk.frontdesk"].search([], limit=2)
        return stations[0] if len(stations) == 1 else False

    @api.onchange("station_id")
    def _onchange_station_company(self):
        if self.station_id and self.station_id.company_id:
            self.company_id = self.station_id.company_id

    @api.depends("check_in", "check_out")
    def _calc_duration(self):
        for visitor in self:
            if visitor.check_in and visitor.check_out and visitor.check_out >= visitor.check_in:
                visitor.duration = round(
                    (visitor.check_out - visitor.check_in).total_seconds() / 3600.0, 2
                )
            else:
                visitor.duration = 1.0

    @api.depends("check_in", "station_id.auto_checkout_hours")
    def _calc_auto_checkout_time(self):
        for visitor in self:
            hours = visitor.station_id.auto_checkout_hours
            if visitor.check_in and hours and hours > 0:
                visitor.auto_checkout_time = visitor.check_in + timedelta(hours=hours)
            else:
                visitor.auto_checkout_time = False

    @api.model_create_multi
    def create(self, vals_list):
        Station = self.env["frontdesk.frontdesk"]
        for vals in vals_list:
            if vals.get("station_id") and not vals.get("company_id"):
                st = Station.browse(vals["station_id"]).sudo()
                if st.company_id:
                    vals["company_id"] = st.company_id.id
            if vals.get("state", "checked_in") == "checked_in" and not vals.get("check_in"):
                vals["check_in"] = fields.Datetime.now()
        visitors = super().create(vals_list)
        checked_in = visitors.filtered(lambda v: v.state == "checked_in")
        if checked_in:
            checked_in._notify()
            checked_in._check_and_notify_visitor()
            checked_in._plan_auto_checkout()
        return visitors

    def write(self, vals):
        reopening = self.env["frontdesk.visitor"]
        if vals.get("state") == "checked_in":
            reopening = self.filtered(lambda v: v.state == "checked_out")
            vals.setdefault("check_in", fields.Datetime.now())
            vals.setdefault("check_out", False)
        elif vals.get("state") == "checked_out" and "check_out" not in vals:
            vals["check_out"] = fields.Datetime.now()
        res = super().write(vals)
        if reopening:
            reopening._notify()
            reopening._check_and_notify_visitor()
            reopening._plan_auto_checkout()
        return res

    def action_check_out(self):
        active_visitors = self.filtered(lambda v: v.state == "checked_in")
        if active_visitors:
            active_visitors.write(
                {
                    "state": "checked_out",
                    "check_out": fields.Datetime.now(),
                }
            )
        return True

    def _plan_auto_checkout(self, once_per_frontdesk=True):
        cron = self.env.ref("frontdesk.cron_auto_checkout_visitors", raise_if_not_found=False)
        if not cron:
            return
        seen_stations = set()
        for visitor in self:
            if not visitor.auto_checkout_time:
                continue
            if once_per_frontdesk and visitor.station_id.id in seen_stations:
                continue
            seen_stations.add(visitor.station_id.id)
            cron.sudo()._trigger(at=visitor.auto_checkout_time)

    @api.model
    def _cron_auto_checkout(self):
        now = fields.Datetime.now()
        candidates = self.search(
            [
                ("state", "=", "checked_in"),
                ("station_id.auto_checkout_hours", ">", 0.0),
            ]
        )
        expired = candidates.filtered(
            lambda v: v.auto_checkout_time and v.auto_checkout_time <= now
        )
        if expired:
            expired.action_check_out()
        return len(expired)

    def _get_host_name(self):
        self.ensure_one()
        return self.host_id.name if self.host_id else ""

    def _notify_by_discuss(self, recipients, msg, is_host=False):
        self.ensure_one()
        root_user = self.env.ref("base.user_root", raise_if_not_found=False)
        odoobot = root_user.partner_id if root_user else self.env.ref(
            "base.partner_root", raise_if_not_found=False
        )
        author_id = odoobot.id if odoobot else self.env.user.partner_id.id
        Channel = (
            self.env["discuss.channel"].with_user(root_user).sudo()
            if root_user
            else self.env["discuss.channel"].sudo()
        )
        for user in recipients.filtered(lambda u: u.active and not u.share and u.partner_id):
            partner_ids = [user.partner_id.id]
            if odoobot and odoobot.id not in partner_ids:
                partner_ids.append(odoobot.id)
            channel = Channel._get_or_create_chat(partner_ids)
            channel.with_context(mail_create_nosubscribe=True).message_post(
                body=msg,
                author_id=author_id,
                message_type="comment",
                subtype_xmlid="mail.mt_comment",
            )

    def _notify_by_email(self):
        self.ensure_one()
        station = self.station_id.sudo()
        host = self.host_id.sudo()
        template = station.mail_template_id
        if not template or not host or not host.work_email:
            return False
        lang = host.user_id.lang or self.env.lang or "en_US"
        self.sudo().with_context(lang=lang).message_post_with_source(
            template,
            email_layout_xmlid="mail.mail_notification_light",
            subtype_xmlid="mail.mt_note",
        )
        return True

    def _notify(self):
        if self.env.context.get("frontdesk_skip_notify"):
            return
        for visitor in self:
            station = visitor.station_id.sudo()
            visitor_label = visitor.name
            if visitor.company:
                visitor_label = f"{visitor.name} ({visitor.company})"

            # 1. Discuss alert to station responsibles
            if station.responsible_ids:
                resp_msg = Markup("<p>%s</p>") % escape(
                    _(
                        "%(visitor)s has checked in at %(station)s.",
                        visitor=visitor_label,
                        station=station.name,
                    )
                )
                visitor._notify_by_discuss(station.responsible_ids, resp_msg, is_host=False)

            # 2. Host notification (Discuss and/or Email)
            if station.host_selection and visitor.host_id:
                host = visitor.host_id.sudo()
                host_user = host.user_id
                reached_discuss = False
                if (
                    station.notify_discuss
                    and host_user
                    and host_user.active
                    and not host_user.share
                ):
                    host_msg = Markup("<p>%s</p>") % escape(
                        _(
                            "Your visitor %(visitor)s has arrived at %(station)s.",
                            visitor=visitor_label,
                            station=station.name,
                        )
                    )
                    visitor._notify_by_discuss(host_user, host_msg, is_host=True)
                    reached_discuss = True
                if station.notify_email or (
                    not reached_discuss and host.work_email and station.mail_template_id
                ):
                    visitor._notify_by_email()

    def _check_resources_leave(self, resources, check_in):
        if not resources or not check_in:
            return self.env["resource.resource"]
        start_dt = check_in if check_in.tzinfo else pytz.UTC.localize(check_in)
        end_dt = start_dt + timedelta(minutes=1)
        leave_resources = self.env["resource.resource"]
        calendars = resources.mapped("calendar_id") | self.company_id.resource_calendar_id
        for cal in calendars:
            if not cal:
                continue
            cal_resources = resources.filtered(
                lambda r, c=cal: (r.calendar_id or self.company_id.resource_calendar_id) == c
            )
            if not cal_resources:
                continue
            cal_tz = pytz.timezone((cal_resources[:1].tz) or "UTC")
            intervals = cal.sudo()._leave_intervals_batch(start_dt, end_dt, {cal_tz: cal_resources})
            for res in cal_resources:
                if intervals.get(res.id):
                    leave_resources |= res
        # Also verify explicit resource.calendar.leaves overlapping check_in
        direct_leaves = (
            self.env["resource.calendar.leaves"]
            .sudo()
            .search(
                [
                    ("resource_id", "in", resources.ids),
                    ("date_from", "<=", check_in + timedelta(minutes=1)),
                    ("date_to", ">=", check_in),
                ]
            )
        )
        if direct_leaves:
            leave_resources |= direct_leaves.mapped("resource_id")
        return leave_resources

    def _prepare_unavailability_body(self, hosts_on_leave):
        lines = []
        for host in hosts_on_leave:
            if host.parent_id:
                lines.append(
                    _(
                        "%(host)s is currently on leave and may be unavailable. "
                        "Their manager is %(manager)s.",
                        host=host.name,
                        manager=host.parent_id.name,
                    )
                )
            else:
                lines.append(
                    _(
                        "%(host)s is currently on leave and may be unavailable.",
                        host=host.name,
                    )
                )
        return Markup("<p>%s</p>") % Markup("<br/>").join(escape(line) for line in lines)

    def _check_and_notify_visitor(self):
        for visitor in self:
            station = visitor.station_id.sudo()
            if not (visitor.host_id and station.ask_email and visitor.email):
                continue
            host = visitor.host_id.sudo()
            resource = host.resource_id
            if not resource:
                continue
            on_leave = visitor._check_resources_leave(
                resource, visitor.check_in or fields.Datetime.now()
            )
            if on_leave:
                body = visitor._prepare_unavailability_body(host)
                visitor.sudo().message_post(
                    body=body,
                    message_type="comment",
                    subtype_xmlid="mail.mt_note",
                )
