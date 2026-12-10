# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import logging

from odoo import api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

SOCIAL_CHANNEL_KEY = "social_post"
SOCIAL_CHANNEL_LABEL = "Social Post"
SOCIAL_TEMPLATE_MODEL = "social.post.template"
PER_ATTENDEE_TRIGGER = "after_sub"


def _assert_broadcast_trigger(records, env):
    blocked = records.filtered(
        lambda row: (
            row.notification_type == SOCIAL_CHANNEL_KEY
            and row.interval_type == PER_ATTENDEE_TRIGGER
        )
    )
    if blocked:
        raise UserError(
            env._(
                "Social post communications broadcast to public accounts with no individual "
                "attendee target, so the per-registration trigger is not permitted."
            )
        )


def _references_social_template(row) -> bool:
    return bool(row.template_ref and row.template_ref._name == SOCIAL_TEMPLATE_MODEL)


class EventMailSocialBridge(models.Model):
    _inherit = "event.mail"

    notification_type = fields.Selection(
        selection_add=[(SOCIAL_CHANNEL_KEY, SOCIAL_CHANNEL_LABEL)],
    )
    template_ref = fields.Reference(
        selection_add=[(SOCIAL_TEMPLATE_MODEL, SOCIAL_CHANNEL_LABEL)],
        ondelete={SOCIAL_TEMPLATE_MODEL: "cascade"},
    )

    @api.constrains("template_ref", "interval_type")
    def _check_interval_type(self):
        _assert_broadcast_trigger(self, self.env)

    @api.depends("template_ref")
    def _compute_notification_type(self):
        super()._compute_notification_type()
        for row in self:
            if _references_social_template(row):
                row.notification_type = SOCIAL_CHANNEL_KEY

    def _template_model_by_notification_type(self):
        mapping = dict(super()._template_model_by_notification_type())
        mapping[SOCIAL_CHANNEL_KEY] = SOCIAL_TEMPLATE_MODEL
        return mapping

    def _filter_template_ref(self):
        eligible = super()._filter_template_ref()
        accountless = self.browse()
        for row in eligible:
            if row.notification_type != SOCIAL_CHANNEL_KEY:
                continue
            template_su = row.template_ref.sudo()
            if not template_su.account_ids:
                _logger.warning(
                    "Skipping event.mail #%s for event #%s: social template #%s has no accounts.",
                    row.id,
                    row.event_id.id,
                    template_su.id,
                )
                accountless |= row
        return eligible - accountless

    def _dispatch_social_scheduler(self, row, mail_slot=False):
        template_su = row.template_ref.sudo()
        if not template_su.exists() or not template_su.account_ids:
            return
        payload = template_su._prepare_social_post_values()
        payload.setdefault("state", "posting")
        payload.setdefault("published_date", fields.Datetime.now())
        created_post = self.env["social.post"].sudo().create(payload)
        created_post._action_post()
        completion = {
            "mail_done": True,
            "mail_count_done": len(template_su.account_ids),
        }
        row.write(completion)
        if mail_slot:
            mail_slot.write(completion)
        elif row.mail_slot_ids:
            row.mail_slot_ids.write(completion)

    def _execute_event_based(self, mail_slot=False):
        social_rows = self.filtered(lambda row: row.notification_type == SOCIAL_CHANNEL_KEY)
        remaining = self - social_rows
        for row in social_rows:
            self._dispatch_social_scheduler(row, mail_slot=mail_slot)
        if remaining:
            return super(EventMailSocialBridge, remaining)._execute_event_based(mail_slot=mail_slot)
        return True
