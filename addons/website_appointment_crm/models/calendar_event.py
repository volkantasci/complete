# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.http import request_var

UTM_FIELDS = (
    (
        "source_id",
        "appointment_source_id",
        "utm.source",
        "odoo_utm_source",
        "appointment_utm_source",
    ),
    (
        "medium_id",
        "appointment_medium_id",
        "utm.medium",
        "odoo_utm_medium",
        "appointment_utm_medium",
    ),
    (
        "campaign_id",
        "appointment_campaign_id",
        "utm.campaign",
        "odoo_utm_campaign",
        "appointment_utm_campaign",
    ),
)


class CalendarEvent(models.Model):
    _inherit = "calendar.event"

    appointment_website_id = fields.Many2one(
        "website",
        string="Booking Website",
        copy=False,
        ondelete="set null",
        index="btree_not_null",
    )
    appointment_source_id = fields.Many2one(
        "utm.source", string="Booking Source", copy=False, ondelete="set null"
    )
    appointment_medium_id = fields.Many2one(
        "utm.medium", string="Booking Medium", copy=False, ondelete="set null"
    )
    appointment_campaign_id = fields.Many2one(
        "utm.campaign", string="Booking Campaign", copy=False, ondelete="set null"
    )

    @api.model
    def _website_appointment_crm_website(self):
        env = self.env
        website_id = env.context.get("appointment_website_id")
        if website_id:
            return env["website"].sudo().browse(int(website_id)).exists()
        if getattr(env, "website", None):
            return env.website
        return env["website"].sudo().browse(0)

    @api.model
    def _website_appointment_crm_utm_value(self, ctx_key, cookie_name):
        """Return the UTM raw name from the request params/cookies or the context."""
        raw = self.env.context.get(ctx_key)
        if raw:
            return str(raw)
        req = request_var.get(None)
        if req is not None:
            raw = req.params.get(cookie_name.replace("odoo_", "")) or req.httprequest.cookies.get(
                cookie_name
            )
            if raw:
                return str(raw)
        return None

    @api.model_create_multi
    def create(self, vals_list):
        UTM = self.env["utm.mixin"].sudo()
        for vals in vals_list:
            app_type = (
                self.env["appointment.type"]
                .sudo()
                .browse(vals.get("appointment_type_id") or [])
                .exists()
            )
            if not app_type:
                continue
            if not vals.get("appointment_website_id"):
                website = self._website_appointment_crm_website()
                if not website and app_type.website_id:
                    website = app_type.website_id
                if website:
                    vals["appointment_website_id"] = website.id
            for type_field, event_field, comodel, cookie_name, ctx_key in UTM_FIELDS:
                if vals.get(event_field):
                    continue
                raw = self._website_appointment_crm_utm_value(ctx_key, cookie_name)
                if raw:
                    record = UTM._find_or_create_record(comodel, raw)
                    if record:
                        vals[event_field] = record.id
                        continue
                if app_type[type_field]:
                    vals[event_field] = app_type[type_field].id
            if not vals.get("appointment_medium_id") and vals.get("appointment_website_id"):
                website_medium = self.env.ref("utm.utm_medium_website", raise_if_not_found=False)
                if website_medium:
                    vals["appointment_medium_id"] = website_medium.id
        return super().create(vals_list)
