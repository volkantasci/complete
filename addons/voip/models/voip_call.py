# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import logging
from datetime import timedelta

from markupsafe import Markup
from odoo import _, api, fields, models
from odoo.addons.phone_validation.tools import phone_validation
from odoo.exceptions import AccessError, UserError
from odoo.tools import SQL

_logger = logging.getLogger(__name__)

CALL_DIRECTION_SELECTION = [
    ("incoming", "Incoming"),
    ("outgoing", "Outgoing"),
]

CALL_STATE_SELECTION = [
    ("calling", "Ringing"),
    ("ongoing", "Ongoing"),
    ("terminated", "Completed"),
    ("aborted", "Aborted"),
    ("missed", "Missed"),
    ("rejected", "Rejected"),
    ("completed_elsewhere", "Completed Elsewhere"),
    ("ended_unexpectedly", "Ended Unexpectedly"),
]

# Allowed transitions per direction: {(direction, from_state): set(allowed_next_states)}
VALID_TRANSITIONS = {
    ("outgoing", "calling"): {"ongoing", "aborted", "rejected", "terminated", "ended_unexpectedly"},
    ("outgoing", "ongoing"): {"terminated", "ended_unexpectedly"},
    ("outgoing", "ended_unexpectedly"): {"ongoing", "terminated", "rejected", "aborted"},
    ("incoming", "calling"): {
        "ongoing",
        "rejected",
        "missed",
        "completed_elsewhere",
        "terminated",
        "ended_unexpectedly",
    },
    ("incoming", "ongoing"): {"terminated", "ended_unexpectedly"},
    ("incoming", "ended_unexpectedly"): {
        "ongoing",
        "terminated",
        "rejected",
        "missed",
        "completed_elsewhere",
    },
    ("incoming", "missed"): {"ongoing", "rejected", "completed_elsewhere"},
    ("incoming", "rejected"): {"ongoing"},
    ("incoming", "completed_elsewhere"): {"ongoing"},
}


def format_duration_seconds(seconds):
    total = max(int(seconds or 0), 0)
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}h {minutes}m {secs}s"
    if minutes:
        return f"{minutes}m {secs}s"
    return f"{secs}s"


class VoipCall(models.Model):
    _name = "voip.call"
    _description = "Phone Call"
    _inherit = ["mail.thread.main.attachment", "voip.phone.country.mixin"]
    _order = "create_date desc, id desc"

    phone_number = fields.Char("Phone Number", required=True, readonly=True)
    phone_number_formatted = fields.Char(
        "Formatted Number", compute="_compute_phone_number_formatted"
    )
    direction = fields.Selection(
        CALL_DIRECTION_SELECTION,
        string="Direction",
        default="outgoing",
        required=True,
        readonly=True,
    )
    state = fields.Selection(
        CALL_STATE_SELECTION,
        string="Status",
        default="calling",
        required=True,
        readonly=True,
        index=True,
    )
    start_date = fields.Datetime("Start Date", readonly=True)
    duration = fields.Integer("Duration", default=0, readonly=True)
    effective_start_date = fields.Datetime(
        "Date", compute="_compute_effective_start_date", store=True, index=True
    )
    end_date = fields.Datetime("End Date", compute="_compute_end_date", store=True)
    duration_human_readable = fields.Char(
        "Duration Label", compute="_compute_duration_human_readable"
    )
    is_production = fields.Boolean("Production Call", default=True, readonly=True)
    is_within_same_company = fields.Boolean(
        "Internal", compute="_compute_is_within_same_company", store=True
    )
    activity_id = fields.Many2one(
        "mail.activity", string="Linked Activity", index="btree_not_null", ondelete="set null"
    )
    activity_res_model = fields.Char(
        related="activity_id.res_model", string="Logged Model", store=True, readonly=True
    )
    activity_res_model_id = fields.Many2one(
        related="activity_id.res_model_id", string="Logged Model Ref", store=True, readonly=True
    )
    activity_res_id = fields.Many2oneReference(
        "Logged On",
        model_field="activity_res_model",
        compute="_compute_activity_res_id",
        store=True,
    )
    activity_mail_message_id = fields.Many2one(
        "mail.message", string="Activity Message", index="btree_not_null", ondelete="set null"
    )
    activity_done_label = fields.Char("Activity Done Label", compute="_compute_activity_done_label")
    partner_id = fields.Many2one("res.partner", string="Contact", index=True, ondelete="set null")
    image_1920 = fields.Image(related="partner_id.image_1920", readonly=True)
    avatar_128 = fields.Image(related="partner_id.avatar_128", readonly=True)
    user_id = fields.Many2one(
        "res.users",
        string="User",
        default=lambda self: self.env.user,
        required=True,
        index=True,
        ondelete="cascade",
    )
    control_handle = fields.Char("Control Handle", readonly=True)
    country_id = fields.Many2one(
        "res.country",
        string="Country",
        compute="_compute_stored_country_id",
        store=True,
        index=True,
    )
    country_flag_url = fields.Char(
        related="country_id.image_url", string="Country Flag", readonly=True
    )
    call_count = fields.Integer("Calls", compute="_compute_call_count")
    artifact_ids = fields.One2many("mail.call.artifact", "voip_call_id", string="Call Recordings")
    has_recording = fields.Boolean(
        "Has Recording", compute="_compute_has_recording", search="_search_has_recording"
    )
    # Captures end timestamp during race conditions (hangup arrives before answer)
    _race_end_date = fields.Datetime("Race End Timestamp", readonly=True)

    def init(self):
        super().init()
        self.env.cr.execute(
            """
            CREATE INDEX IF NOT EXISTS voip_call_user_create_partner_idx
            ON voip_call (user_id, create_date DESC, partner_id)
            WHERE partner_id IS NOT NULL
            """
        )
        self.env.cr.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS voip_call_active_control_handle_uniq
            ON voip_call (control_handle, user_id, direction)
            WHERE control_handle IS NOT NULL AND state IN ('calling', 'ongoing')
            """
        )

    def _phone_get_number_fields(self):
        return ["phone_number"]

    @api.depends("direction", "partner_id.name", "phone_number")
    def _compute_display_name(self):
        for rec in self:
            party = rec.partner_id.name or rec.phone_number or _("Unknown")
            if rec.direction == "incoming":
                rec.display_name = _("Call from %(party)s", party=party)
            else:
                rec.display_name = _("Call to %(party)s", party=party)

    @api.depends("phone_number", "phone_country_id", "country_id")
    def _compute_phone_number_formatted(self):
        for rec in self:
            if not rec.phone_number:
                rec.phone_number_formatted = ""
                continue
            ctry = rec.country_id or rec.phone_country_id or rec.user_id.company_id.country_id
            if ctry:
                rec.phone_number_formatted = phone_validation.phone_format(
                    rec.phone_number,
                    ctry.code,
                    ctry.phone_code,
                    force_format="INTERNATIONAL",
                    raise_exception=False,
                )
            else:
                rec.phone_number_formatted = rec.phone_number

    @api.depends("phone_country_id")
    def _compute_stored_country_id(self):
        for rec in self:
            rec.country_id = rec.phone_country_id

    @api.depends("start_date", "create_date")
    def _compute_effective_start_date(self):
        for rec in self:
            rec.effective_start_date = rec.start_date or rec.create_date or fields.Datetime.now()

    def _search_effective_start_date(self, operator, value):
        if not value:
            return [("create_date", operator, value)]
        return [
            "|",
            "&",
            ("start_date", "!=", False),
            ("start_date", operator, value),
            "&",
            ("start_date", "=", False),
            ("create_date", operator, value),
        ]

    @api.depends("start_date", "create_date", "duration")
    def _compute_end_date(self):
        for rec in self:
            base_dt = rec.start_date or rec.create_date
            if base_dt:
                secs = max(int(rec.duration or 0), 1) if rec.duration else 60
                rec.end_date = base_dt + timedelta(seconds=secs)
            else:
                rec.end_date = False

    @api.depends("duration")
    def _compute_duration_human_readable(self):
        for rec in self:
            rec.duration_human_readable = format_duration_seconds(rec.duration)

    @api.depends("user_id.partner_id.commercial_partner_id", "partner_id.commercial_partner_id")
    def _compute_is_within_same_company(self):
        for rec in self:
            user_comm = rec.user_id.partner_id.commercial_partner_id
            partner_comm = rec.partner_id.commercial_partner_id
            rec.is_within_same_company = bool(
                user_comm and partner_comm and user_comm == partner_comm
            )

    @api.depends("activity_id.res_id")
    def _compute_activity_res_id(self):
        for rec in self:
            rec.activity_res_id = rec.activity_id.res_id if rec.activity_id else 0

    @api.depends("duration_human_readable")
    def _compute_activity_done_label(self):
        for rec in self:
            rec.activity_done_label = _("Call done (%(dur)s)", dur=rec.duration_human_readable)

    def _compute_call_count(self):
        if not self.ids:
            for rec in self:
                rec.call_count = 0
            return
        for rec in self:
            conds = []
            if rec.partner_id:
                conds.append(("partner_id", "=", rec.partner_id.id))
            if rec.phone_number:
                conds.append(("phone_number", "=", rec.phone_number))
            if not conds:
                rec.call_count = 0
            elif len(conds) == 2:
                rec.call_count = self.search_count(["|", conds[0], conds[1]])
            else:
                rec.call_count = self.search_count(conds)

    @api.depends("artifact_ids", "artifact_ids.recording_upload_pending")
    def _compute_has_recording(self):
        if not self.ids:
            for rec in self:
                rec.has_recording = False
            return
        self.env.cr.execute(
            """
            SELECT DISTINCT voip_call_id
            FROM mail_call_artifact
            WHERE voip_call_id = ANY(%s)
              AND COALESCE(recording_upload_pending, FALSE) = FALSE
            """,
            [self.ids],
        )
        recorded_ids = {row[0] for row in self.env.cr.fetchall()}
        for rec in self:
            rec.has_recording = rec.id in recorded_ids

    def _search_has_recording(self, operator, value):
        want = bool(value) if operator == "=" else not bool(value)
        sql = SQL(
            """
            SELECT voip_call_id
            FROM mail_call_artifact
            WHERE voip_call_id IS NOT NULL
              AND COALESCE(recording_upload_pending, FALSE) = FALSE
            """
        )
        return [("id", "in" if want else "not in", sql)]

    # ------------------------------------------------------------------
    # CRUD & Presence Sync
    # ------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records.mapped("user_id")._sync_voip_active_call_presence()
        return records

    def write(self, vals):
        prev_users = self.mapped("user_id")
        res = super().write(vals)
        if any(k in vals for k in ("state", "direction", "user_id", "start_date", "create_date")):
            (prev_users | self.mapped("user_id"))._sync_voip_active_call_presence()
        return res

    def unlink(self):
        affected_users = self.mapped("user_id")
        call_ids_by_user = {}
        for rec in self:
            call_ids_by_user.setdefault(rec.user_id, []).append(rec.id)
        res = super().unlink()
        affected_users._sync_voip_active_call_presence()
        for usr, cids in call_ids_by_user.items():
            usr.partner_id._bus_send("voip.call/delete", {"ids": cids})
        return res

    def _sync_has_active_call(self):
        self.mapped("user_id")._sync_voip_active_call_presence()

    # ------------------------------------------------------------------
    # Serialization & Bus Helpers
    # ------------------------------------------------------------------

    def _store_voip_fields(self):
        """Return JSON-serializable payloads for the VoIP softphone store."""
        items = []
        for rec in self:
            partner = rec.partner_id
            act = rec.activity_id
            act_partner = (
                act._voip_partner_for_record(act.res_model, act.res_id)
                if act
                else self.env["res.partner"]
            )
            items.append(
                {
                    "id": rec.id,
                    "display_name": rec.display_name,
                    "phone_number": rec.phone_number,
                    "phone_number_formatted": rec.phone_number_formatted or rec.phone_number,
                    "direction": rec.direction,
                    "state": rec.state,
                    "start_date": fields.Datetime.to_string(rec.start_date)
                    if rec.start_date
                    else False,
                    "effective_start_date": fields.Datetime.to_string(rec.effective_start_date)
                    if rec.effective_start_date
                    else False,
                    "create_date": fields.Datetime.to_string(rec.create_date)
                    if rec.create_date
                    else False,
                    "end_date": fields.Datetime.to_string(rec.end_date) if rec.end_date else False,
                    "duration": rec.duration or 0,
                    "duration_human_readable": rec.duration_human_readable,
                    "is_production": rec.is_production,
                    "has_recording": rec.has_recording,
                    "country_id": rec.country_id.id or False,
                    "country_code": rec.country_id.code or "",
                    "country_name": rec.country_id.name or "",
                    "country_flag_url": rec.country_flag_url or "",
                    "control_handle": rec.control_handle or "",
                    "activity_id": act.id if act else False,
                    "activity_res_model": rec.activity_res_model or False,
                    "activity_res_id": rec.activity_res_id or False,
                    "activity_partner": (
                        {
                            "id": act_partner.id,
                            "name": act_partner.name or act_partner.display_name,
                            "display_name": act_partner.display_name,
                            "email": act_partner.email or "",
                            "avatar_url": f"/web/image/res.partner/{act_partner.id}/avatar_128",
                        }
                        if act_partner
                        else False
                    ),
                    "user_id": rec.user_id.id,
                    "partner": (
                        {
                            "id": partner.id,
                            "name": partner.name or partner.display_name,
                            "display_name": partner.display_name,
                            "email": partner.email or "",
                            "phone": partner.phone or "",
                            "function": partner.function or "",
                            "parent_name": partner.parent_id.name if partner.parent_id else "",
                            "avatar_url": f"/web/image/res.partner/{partner.id}/avatar_128",
                            "im_status": partner.im_status
                            if hasattr(partner, "im_status")
                            else "offline",
                            "is_internal": bool(partner.user_ids.filtered(lambda u: not u.share)),
                        }
                        if partner
                        else False
                    ),
                }
            )
        return items

    def _notify_call_update(self, include_missed=False):
        for rec in self:
            payload = {"store_data": rec._store_voip_fields()}
            if include_missed:
                payload["missedCalls"] = rec.user_id.sudo()._get_missed_calls_count()
            rec.user_id.partner_id._bus_send("voip.call/update", payload)

    def _assert_transition_allowed(self, target_state):
        self.ensure_one()
        if self.state == target_state:
            return False
        allowed = VALID_TRANSITIONS.get((self.direction, self.state), set())
        if target_state not in allowed:
            raise UserError(
                _(
                    "Cannot transition %(direction)s call from '%(src)s' to '%(dst)s'.",
                    direction=self.direction,
                    src=self.state,
                    dst=target_state,
                )
            )
        return True

    def _check_call_owner_or_officer(self):
        self.ensure_one()
        if not self.has_access("read"):
            raise AccessError(_("You do not have access to this call record."))
        if self.user_id != self.env.user and not self.env.user.has_group("voip.group_voip_officer"):
            raise AccessError(_("Only the call owner or a Phone Officer can modify this call."))

    def _resolve_partner_by_phone(self, phone_number):
        if not phone_number:
            return self.env["res.partner"]
        Partner = self.env["res.partner"]
        cleaned = "".join(ch for ch in str(phone_number) if ch.isdigit() or ch == "+")
        domain = [("phone", "=", phone_number)]
        if "phone_sanitized" in Partner._fields and cleaned:
            domain = ["|", ("phone_sanitized", "=", cleaned), ("phone", "=", phone_number)]
        return Partner.search(domain, limit=1)

    def _ensure_call_activity_for_record(self, res_model, res_id, phone_number):
        if not res_model or not res_id or res_model not in self.env:
            return self.env["mail.activity"]
        target = self.env[res_model].browse(int(res_id))
        if not target.exists() or not hasattr(target, "activity_schedule"):
            return self.env["mail.activity"]
        call_type = self.env["voip.activity.mixin"]._voip_ensure_phonecall_activity_type()
        today = fields.Date.context_today(self)
        act = target.activity_schedule(
            activity_type_id=call_type.id,
            date_deadline=today,
            user_id=self.env.uid,
            automated=True,
        )
        if phone_number and not act.phone:
            act.sudo().write({"phone": phone_number})
        return act

    def _cleanup_automated_activity(self):
        for rec in self:
            act = rec.activity_id.sudo()
            if act and act.exists() and act.automated and not act.date_done:
                rec.sudo().write({"activity_id": False})
                act.unlink()

    # ------------------------------------------------------------------
    # Softphone RPC Lifecycle Endpoints
    # ------------------------------------------------------------------

    @api.model
    def get_or_create(
        self,
        phone_number,
        direction="outgoing",
        control_handle=False,
        partner_id=False,
        activity_id=False,
        res_model=False,
        res_id=False,
    ):
        user = self.env.user
        if control_handle:
            existing = self.sudo().search(
                [
                    ("control_handle", "=", control_handle),
                    ("user_id", "=", user.id),
                    ("direction", "=", direction),
                    ("state", "in", ("calling", "ongoing")),
                ],
                limit=1,
            )
            if existing:
                return existing._store_voip_fields()[0]

        provider = user.sudo().voip_provider_id
        is_prod = bool(provider and provider.mode == "prod")

        partner = (
            self.env["res.partner"].browse(int(partner_id))
            if partner_id
            else self.env["res.partner"]
        )
        if partner and not partner.exists():
            partner = self.env["res.partner"]

        activity = (
            self.env["mail.activity"].browse(int(activity_id))
            if activity_id
            else self.env["mail.activity"]
        )
        if activity and not activity.exists():
            activity = self.env["mail.activity"]

        if not partner and res_model and res_id and res_model in self.env:
            rec_obj = self.env[res_model].browse(int(res_id))
            if rec_obj.exists():
                if res_model == "res.partner":
                    partner = rec_obj
                elif hasattr(rec_obj, "_mail_get_partners"):
                    partners_map = rec_obj._mail_get_partners()
                    cand = partners_map.get(rec_obj.id)
                    if cand:
                        partner = cand[:1]
                elif "partner_id" in rec_obj._fields and rec_obj.partner_id:
                    partner = rec_obj.partner_id

        if not partner and phone_number:
            partner = self._resolve_partner_by_phone(phone_number)

        if direction == "outgoing" and not activity and res_model and res_id:
            activity = self._ensure_call_activity_for_record(res_model, res_id, phone_number)

        call = self.sudo().create(
            {
                "phone_number": phone_number or "",
                "direction": direction,
                "state": "calling",
                "user_id": user.id,
                "partner_id": partner.id if partner else False,
                "activity_id": activity.id if activity else False,
                "control_handle": control_handle or False,
                "is_production": is_prod,
            }
        )
        call._notify_call_update()
        return call._store_voip_fields()[0]

    @api.model
    def create_and_format(self, **kwargs):
        return self.get_or_create(**kwargs)

    @api.model
    def get_by_id(self, call_id):
        call = self.browse(int(call_id))
        if not call.exists():
            return False
        call.check_access("read")
        return call._store_voip_fields()[0]

    @api.model
    def get_prefill_data(self, res_model, res_id):
        if not res_model or not res_id or res_model not in self.env:
            return {}
        rec = self.env[res_model].browse(int(res_id))
        if not rec.exists() or not rec.has_access("read"):
            return {}
        partner = self.env["res.partner"]
        phone = ""
        if res_model == "res.partner":
            partner = rec
            phone = rec.phone or ""
        else:
            for fname in ("phone", "partner_phone", "mobile"):
                if fname in rec._fields and rec[fname]:
                    phone = rec[fname]
                    break
            if "partner_id" in rec._fields and rec.partner_id:
                partner = rec.partner_id
                if not phone and partner.phone:
                    phone = partner.phone
        if not phone:
            return {}
        return {
            "phone_number": phone,
            "partner_id": partner.id if partner else False,
            "partner_name": partner.display_name if partner else rec.display_name,
            "res_model": res_model,
            "res_id": rec.id,
        }

    @api.model
    def get_recent_phone_calls(self, offset=0, limit=13, partner_id=False, search_terms=""):
        domain = [("user_id", "=", self.env.uid)]
        if partner_id:
            domain.append(("partner_id", "=", int(partner_id)))
        if search_terms:
            term = search_terms.strip()
            domain.extend(
                [
                    "|",
                    ("partner_id.name", "ilike", term),
                    ("phone_number", "ilike", term),
                ]
            )
        calls = self.search(
            domain,
            offset=int(offset or 0),
            limit=int(limit or 13),
            order="create_date desc, id desc",
        )
        return calls._store_voip_fields()

    @api.model
    def get_contact_info(self, number):
        partner = self._resolve_partner_by_phone(number)
        if not partner:
            return False
        return partner._store_voip_fields()[0]

    def start_call(self, start_date=False):
        self.ensure_one()
        self._check_call_owner_or_officer()
        start_dt = fields.Datetime.to_datetime(start_date) if start_date else fields.Datetime.now()
        # Race recovery: end_call arrived before start_call (state is already 'terminated')
        if self.state == "terminated":
            end_dt = self._race_end_date or self.start_date or fields.Datetime.now()
            if start_dt and end_dt and start_dt <= end_dt:
                secs = max(0, round((end_dt - start_dt).total_seconds()))
                self.sudo().write({"start_date": start_dt, "duration": secs})
                self.sudo().update_activity_message()
                self._notify_call_update()
            return self._store_voip_fields()[0]

        if self._assert_transition_allowed("ongoing"):
            self.sudo().write({"state": "ongoing", "start_date": start_dt})
            self._notify_call_update()
        return self._store_voip_fields()[0]

    def end_call(self, end_date=False, activity_name=False):
        self.ensure_one()
        self._check_call_owner_or_officer()
        end_dt = fields.Datetime.to_datetime(end_date) if end_date else fields.Datetime.now()
        if self._assert_transition_allowed("terminated"):
            if self.start_date:
                secs = max(0, round((end_dt - self.start_date).total_seconds()))
                vals = {"state": "terminated", "duration": secs}
            else:
                # Race condition: hangup arrived before answer
                vals = {
                    "state": "terminated",
                    "start_date": end_dt,
                    "duration": 0,
                    "_race_end_date": end_dt,
                }
            self.sudo().write(vals)
            if self.activity_id and not self.activity_id.date_done:
                if activity_name and not self.activity_id.summary:
                    self.activity_id.sudo().write({"summary": activity_name})
                self.activity_id.sudo().action_done()
            self.sudo().update_activity_message()
            self._notify_call_update()
        return self._store_voip_fields()[0]

    def _apply_terminal_transition(
        self, next_state, *, cleanup_outgoing=False, notify_missed=False
    ):
        self.ensure_one()
        self._check_call_owner_or_officer()
        if self._assert_transition_allowed(next_state):
            self.sudo().write({"state": next_state})
            if cleanup_outgoing and self.direction == "outgoing":
                self._cleanup_automated_activity()
            self._notify_call_update(include_missed=notify_missed)
        return self._store_voip_fields()[0]

    def abort_call(self):
        return self._apply_terminal_transition("aborted", cleanup_outgoing=True)

    def reject_call(self):
        return self._apply_terminal_transition("rejected", cleanup_outgoing=True)

    def miss_call(self):
        return self._apply_terminal_transition("missed", notify_missed=True)

    def complete_call_elsewhere(self):
        return self._apply_terminal_transition("completed_elsewhere")

    def update_phone_number(self, phone_number):
        self.ensure_one()
        self._check_call_owner_or_officer()
        vals = {"phone_number": phone_number or ""}
        if not self.partner_id and phone_number:
            partner = self._resolve_partner_by_phone(phone_number)
            if partner:
                vals["partner_id"] = partner.id
        self.sudo().write(vals)
        self._notify_call_update()
        return self._store_voip_fields()[0]

    def update_activity_message(self):
        """Render clickable 'Call done (<duration>)' link and recording icon in Chatter (R9)."""
        for rec in self:
            msg = rec.activity_mail_message_id.sudo()
            if not msg or not msg.exists():
                continue
            call_url = f"/odoo/voip.call/{rec.id}"
            label = rec.activity_done_label
            summary_part = ""
            if rec.activity_id and rec.activity_id.summary and rec.activity_id.summary != _("Call"):
                summary_part = Markup(" - %s") % rec.activity_id.summary
            rec_badge = (
                Markup(' <i class="oi text-muted ms-1" data-icon="graphic_eq" title="Recorded"/>')
                if rec.has_recording
                else Markup("")
            )
            note_html = Markup("")
            if rec.activity_id and rec.activity_id.note:
                note_html = Markup(
                    '<div class="o_mail_activity_note pt-1 fst-italic">%s</div>'
                ) % Markup(rec.activity_id.note)
            body = Markup(
                '<div class="o_voip_call_activity_done">'
                '<p class="o_mail_activity_title mb-1">'
                '<span class="oi oi-fw oi-filled me-1" data-icon="phone"></span>'
                '<a href="%s" class="fw-bold">%s</a>%s%s'
                "</p>%s</div>"
            ) % (call_url, label, summary_part, rec_badge, note_html)
            msg.write({"body": body})

    # ------------------------------------------------------------------
    # Actions & Utility Helpers
    # ------------------------------------------------------------------

    def action_open_calls(self):
        self.ensure_one()
        conds = []
        if self.partner_id:
            conds.append(("partner_id", "=", self.partner_id.id))
        if self.phone_number:
            conds.append(("phone_number", "=", self.phone_number))
        domain = ["|", conds[0], conds[1]] if len(conds) == 2 else conds
        return {
            "type": "ir.actions.act_window",
            "name": _("Calls"),
            "res_model": "voip.call",
            "view_mode": "list,kanban,calendar,graph,pivot,form",
            "views": [
                [False, "list"],
                [False, "kanban"],
                [False, "calendar"],
                [False, "graph"],
                [False, "pivot"],
                [False, "form"],
            ],
            "domain": domain,
            "context": {"search_default_my_calls": 0},
        }

    def action_log_call(self):
        self.ensure_one()
        view_id = self.env.ref("voip.voip_activity_schedule_form_view").id
        call_type = self.env["voip.activity.mixin"]._voip_ensure_phonecall_activity_type()
        return {
            "type": "ir.actions.act_window",
            "name": _("Log Activity in Chatter"),
            "res_model": "mail.activity.schedule",
            "view_mode": "form",
            "view_id": view_id,
            "views": [[view_id, "form"]],
            "target": "new",
            "context": {
                "default_call_id": self.id,
                "default_activity_type_id": call_type.id,
                "default_contact_id": self.partner_id.id if self.partner_id else False,
                "default_res_model_selection": "res.partner",
            },
        }

    @api.model
    def _get_number_of_missed_calls(self, user=None):
        target_user = user or self.env.user
        return target_user.sudo()._get_missed_calls_count()

    @api.model
    def _get_prioritized_contacts(self, candidate_partner_ids, limit=3):
        """Return up to `limit` partner IDs most recently called by the current user."""
        if not candidate_partner_ids or not limit:
            return []
        self.env.cr.execute(
            """
            SELECT partner_id
            FROM voip_call
            WHERE user_id = %s
              AND partner_id = ANY(%s)
            GROUP BY partner_id
            ORDER BY MAX(create_date) DESC, MAX(id) DESC
            LIMIT %s
            """,
            [self.env.uid, list(candidate_partner_ids), int(limit)],
        )
        return [row[0] for row in self.env.cr.fetchall()]

    @api.model
    def _cleanup_stuck_calls(self):
        """Monthly scheduled job transitioning stuck calling (>5m) and ongoing (>4h) calls (R11)."""
        now = fields.Datetime.now()
        calling_cutoff = now - timedelta(minutes=5)
        ongoing_cutoff = now - timedelta(hours=4)
        stuck_calling = self.sudo().search(
            [
                ("state", "=", "calling"),
                ("create_date", "<", calling_cutoff),
            ]
        )
        stuck_ongoing = self.sudo().search(
            [
                ("state", "=", "ongoing"),
                "|",
                "&",
                ("start_date", "!=", False),
                ("start_date", "<", ongoing_cutoff),
                "&",
                ("start_date", "=", False),
                ("create_date", "<", ongoing_cutoff),
            ]
        )
        all_stuck = stuck_calling | stuck_ongoing
        if all_stuck:
            all_stuck.write({"state": "ended_unexpectedly"})
            stuck_calling.filtered(
                lambda c: c.direction == "outgoing"
            )._cleanup_automated_activity()
            all_stuck._notify_call_update()
        return len(all_stuck)
