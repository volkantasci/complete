# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, fields, models
from odoo.exceptions import UserError


class VoipActivityMixin(models.AbstractModel):
    _name = "voip.activity.mixin"
    _description = "VoIP Call Activity Queue Mixin"

    def _voip_get_phone_for_queue(self):
        self.ensure_one()
        for fname in ("phone", "mobile"):
            if fname in self._fields and self[fname]:
                return self[fname]
        return ""

    def _voip_ensure_phonecall_activity_type(self):
        ActivityType = self.env["mail.activity.type"].sudo()
        call_type = self.env.ref("mail.mail_activity_data_call", raise_if_not_found=False)
        if call_type and call_type.category == "phonecall" and call_type.active:
            return call_type
        found = ActivityType.search([("category", "=", "phonecall")], limit=1)
        if found:
            return found
        return ActivityType.create(
            {
                "name": _("Call"),
                "summary": _("Call"),
                "category": "phonecall",
                "icon": "phone",
                "sequence": 2,
            }
        )

    def create_call_activity(self):
        """Schedule today's phone-call activity for every selected record lacking one."""
        if not self:
            return self.env["mail.activity"]

        missing = [
            rec.display_name or str(rec.id) for rec in self if not rec._voip_get_phone_for_queue()
        ]
        if missing:
            names = ", ".join(missing)
            raise UserError(
                _(
                    "Cannot add contacts without a phone number to your call queue: %(contacts)s.",
                    contacts=names,
                )
            )

        call_type = self._voip_ensure_phonecall_activity_type()
        today = fields.Date.context_today(self)
        Activity = self.env["mail.activity"]
        existing = Activity.search(
            [
                ("res_model", "=", self._name),
                ("res_id", "in", self.ids),
                ("user_id", "=", self.env.uid),
                ("activity_type_id.category", "=", "phonecall"),
                ("date_deadline", "<=", today),
            ]
        )
        already_queued_ids = set(existing.mapped("res_id"))
        created = Activity.browse()
        for rec in self:
            if rec.id in already_queued_ids:
                continue
            created |= rec.activity_schedule(
                activity_type_id=call_type.id,
                date_deadline=today,
                user_id=self.env.uid,
            )
        return created

    def create_call_in_queue(self, summary=False, date_deadline=False):
        """Schedule a phone-call activity in the current user's queue with optional summary/date."""
        self.ensure_one()
        phone_val = self._voip_get_phone_for_queue()
        if not phone_val:
            raise UserError(
                _(
                    "Cannot add contacts without a phone number to your call queue: %(contacts)s.",
                    contacts=self.display_name or str(self.id),
                )
            )
        call_type = self._voip_ensure_phonecall_activity_type()
        deadline = date_deadline or fields.Date.context_today(self)
        act = self.activity_schedule(
            activity_type_id=call_type.id,
            summary=summary or call_type.name,
            date_deadline=deadline,
            user_id=self.env.uid,
        )
        if not act.phone:
            act.sudo().write({"phone": phone_val})
        return act

    def delete_call_in_queue(self):
        """Remove pending phone-call activities assigned to the current user for these records."""
        if not self:
            return
        activities = self.env["mail.activity"].search(
            [
                ("res_model", "=", self._name),
                ("res_id", "in", self.ids),
                ("user_id", "=", self.env.uid),
                ("activity_type_id.category", "=", "phonecall"),
            ]
        )
        if activities:
            activities.unlink()
