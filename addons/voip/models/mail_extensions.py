# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import _, api, fields, models


class MailActivity(models.Model):
    _name = "mail.activity"
    _inherit = ["mail.activity", "voip.phone.country.mixin"]

    call_ids = fields.One2many(
        comodel_name="voip.call",
        inverse_name="activity_id",
        string="Phone Calls",
    )

    def _phone_get_number_fields(self):
        return ["phone"]

    def _notify_refresh_call_activities(self, users):
        for user in users:
            if user and user.partner_id:
                user.partner_id._bus_send("refresh_call_activities", {})

    @api.model_create_multi
    def create(self, vals_list):
        activities = super().create(vals_list)
        call_acts = activities.filtered(lambda a: a.activity_type_id.category == "phonecall")
        if call_acts:
            self._notify_refresh_call_activities(call_acts.mapped("user_id"))
        return activities

    def write(self, vals):
        prev_users = self.filtered(lambda a: a.activity_type_id.category == "phonecall").mapped(
            "user_id"
        )
        res = super().write(vals)
        if any(
            k in vals
            for k in ("date_deadline", "user_id", "activity_type_id", "summary", "phone", "active")
        ):
            now_users = self.filtered(lambda a: a.activity_type_id.category == "phonecall").mapped(
                "user_id"
            )
            self._notify_refresh_call_activities(prev_users | now_users)
        return res

    def _action_done(self, feedback=False, attachment_ids=None):
        call_users = self.filtered(lambda a: a.activity_type_id.category == "phonecall").mapped(
            "user_id"
        )
        calls_by_act = {act.id: act.call_ids for act in self if act.call_ids}
        messages = super()._action_done(feedback=feedback, attachment_ids=attachment_ids)
        if calls_by_act and messages:
            msg_list = list(messages)
            for idx, act in enumerate(self):
                linked_calls = calls_by_act.get(act.id)
                if linked_calls:
                    target_msg = msg_list[idx] if idx < len(msg_list) else msg_list[-1]
                    linked_calls.sudo().write({"activity_mail_message_id": target_msg.id})
                    linked_calls.sudo().update_activity_message()
        if call_users:
            self._notify_refresh_call_activities(call_users)
        return messages

    def action_done(self):
        linked_calls = self.mapped("call_ids")
        res = super().action_done()
        if linked_calls:
            linked_calls._notify_call_update()
        return res

    def _store_voip_fields(self):
        out = []
        today = fields.Date.context_today(self)
        partners = self._voip_partner_by_record()
        for act in self:
            partner = partners[(act.res_model or "", act.res_id or 0)]
            ctry = act.phone_country_id or (partner.country_id if partner else False)
            out.append(
                {
                    "id": act.id,
                    "summary": act.summary or act.activity_type_id.name or _("Call"),
                    "note": act.note or "",
                    "phone": act.phone or "",
                    "date_deadline": fields.Date.to_string(act.date_deadline)
                    if act.date_deadline
                    else False,
                    "is_overdue": bool(act.date_deadline and act.date_deadline < today),
                    "is_today": bool(act.date_deadline and act.date_deadline == today),
                    "res_model": act.res_model or False,
                    "res_id": act.res_id or False,
                    "res_name": act.res_name or "",
                    "country_flag_url": ctry.image_url if ctry else "",
                    "partner": (
                        {
                            "id": partner.id,
                            "name": partner.name or partner.display_name,
                            "display_name": partner.display_name,
                            "email": partner.email or "",
                            "function": partner.function or "",
                            "parent_name": partner.parent_id.name if partner.parent_id else "",
                            "avatar_url": f"/web/image/res.partner/{partner.id}/avatar_128",
                        }
                        if partner
                        else False
                    ),
                }
            )
        return out

    def _voip_partner_by_record(self):
        """Resolve each activity contact once per (model, record id) pair (R56.1).

        Two activities of different models that share the same numeric record id
        never share a partner: the map is keyed by both model and res id.
        """
        partners = {}
        for act in self:
            key = (act.res_model or "", act.res_id or 0)
            if key not in partners:
                partners[key] = self._voip_partner_for_record(act.res_model, act.res_id)
        return partners

    @api.model
    def _voip_partner_for_record(self, res_model, res_id):
        if not res_model or not res_id:
            return self.env["res.partner"]
        if res_model == "res.partner":
            return self.env["res.partner"].browse(res_id).exists()
        if res_model in self.env:
            target = self.env[res_model].browse(res_id).exists()
            if target and "partner_id" in target._fields:
                return target.partner_id
        return self.env["res.partner"]

    @api.model
    def get_today_call_activities(self, search_terms=""):
        """Return overdue and due-today phonecall activities with a phone number (R8)."""
        today = fields.Date.context_today(self)
        domain = [
            ("user_id", "=", self.env.uid),
            ("activity_type_id.category", "=", "phonecall"),
            ("date_deadline", "<=", today),
            ("phone", "!=", False),
            ("phone", "!=", ""),
        ]
        activities = self.search(domain, order="date_deadline asc, id asc")
        allowed_companies = set(self.env.companies.ids)
        eligible = self.browse()
        term = (search_terms or "").strip().lower()
        for act in activities:
            if act.res_model and act.res_id and act.res_model in self.env:
                rec = self.env[act.res_model].browse(act.res_id)
                if not rec.exists() or not rec.has_access("read"):
                    continue
                if (
                    "company_id" in rec._fields
                    and rec.company_id
                    and rec.company_id.id not in allowed_companies
                ):
                    continue
            if term:
                haystack = " ".join(filter(None, [act.res_name, act.summary, act.phone])).lower()
                if term not in haystack:
                    continue
            eligible |= act
        return eligible._store_voip_fields()


class MailCallArtifact(models.Model):
    _inherit = "mail.call.artifact"

    voip_call_id = fields.Many2one("voip.call", string="Phone Call", ondelete="cascade", index=True)

    _artifact_has_possessor = models.Constraint(
        "CHECK(num_nonnulls(discuss_call_history_id, voip_call_id) = 1)",
        "Artifact must be linked to strictly one call source.",
    )

    @api.constrains("start_ms", "end_ms", "discuss_call_history_id", "voip_call_id")
    def _constrains_artifacts_overlap(self):
        return super()._constrains_artifacts_overlap()

    def _get_artifacts_grouped_by_call(self):
        grouped_map = super()._get_artifacts_grouped_by_call()
        linked_calls = self.mapped("voip_call_id")
        if linked_calls:
            for call_rec, art_set in linked_calls.artifact_ids.grouped("voip_call_id").items():
                grouped_map[call_rec] = art_set
        return grouped_map

    def _get_related_call(self):
        self.ensure_one()
        return self.voip_call_id or super()._get_related_call()

    @api.autovacuum
    def _gc_demo_recordings(self):
        """Purge demo call recordings older than 24 hours (R10)."""
        cutoff_dt = fields.Datetime.now() - timedelta(days=1)
        expired = self.sudo().search(
            [
                ("voip_call_id", "!=", False),
                ("voip_call_id.is_production", "=", False),
                ("create_date", "<", cutoff_dt),
            ]
        )
        if expired:
            expired.unlink()


class MailActivitySchedule(models.TransientModel):
    _inherit = "mail.activity.schedule"

    call_id = fields.Many2one("voip.call", string="Phone Call", ondelete="cascade")
    is_in_call = fields.Boolean("Call Still Active", compute="_compute_is_in_call")
    res_model_selection = fields.Selection(
        "_selection_res_model", string="Record Type", default="res.partner"
    )
    contact_id = fields.Many2one("res.partner", string="Contact")
    contact_id_domain = fields.Json("Contact Domain", compute="_compute_voip_schedule_domains")
    activity_type_id_domain = fields.Json(
        "Activity Type Domain", compute="_compute_voip_schedule_domains"
    )

    @api.model
    def _selection_res_model(self):
        return [("res.partner", _("Contact"))]

    @api.model
    def _get_res_model_fields(self):
        return {"res.partner": "contact_id"}

    @api.depends("call_id.state")
    def _compute_is_in_call(self):
        for wiz in self:
            wiz.is_in_call = bool(wiz.call_id and wiz.call_id.state in ("calling", "ongoing"))

    @api.depends("call_id", "res_model_selection")
    def _compute_voip_schedule_domains(self):
        for wiz in self:
            wiz.contact_id_domain = []
            wiz.activity_type_id_domain = [("category", "=", "phonecall")]

    @api.onchange("call_id")
    def _onchange_call_id(self):
        for wiz in self:
            if wiz.call_id:
                if wiz.call_id.partner_id and not wiz.contact_id:
                    wiz.contact_id = wiz.call_id.partner_id
                if not wiz.activity_type_id:
                    wiz.activity_type_id = self.env[
                        "voip.activity.mixin"
                    ]._voip_ensure_phonecall_activity_type()

    def _action_schedule_activities(self):
        if not self.call_id:
            return super()._action_schedule_activities()
        model_fields = self._get_res_model_fields()
        target_model = self.res_model_selection or "res.partner"
        field_name = model_fields.get(target_model, "contact_id")
        target_rec = getattr(self, field_name, False)
        if not target_rec:
            target_rec = self.call_id.partner_id
        if not target_rec:
            return super()._action_schedule_activities()

        call_type = (
            self.activity_type_id
            or self.env["voip.activity.mixin"]._voip_ensure_phonecall_activity_type()
        )
        act = target_rec.activity_schedule(
            activity_type_id=call_type.id,
            summary=self.summary or _("Call"),
            note=self.note or False,
            date_deadline=self.date_deadline or fields.Date.context_today(self),
            user_id=self.activity_user_id.id or self.env.uid,
        )
        call = self.call_id.sudo()
        vals = {"activity_id": act.id}
        if target_model == "res.partner" and not call.partner_id:
            vals["partner_id"] = target_rec.id
        call.write(vals)
        if call.state not in ("calling", "ongoing"):
            act.sudo().action_done()
        call._notify_call_update()
        return act

    def action_log_voip_call(self):
        self.ensure_one()
        self._action_schedule_activities()
        return {"type": "ir.actions.act_window_close"}


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    module_voip = fields.Boolean(string="Phone")
