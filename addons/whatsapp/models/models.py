# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import api, models

from ..tools.whatsapp_utils import format_wa_phone


class BaseModelWhatsApp(models.AbstractModel):
    _inherit = "base"

    def _whatsapp_phone_format(
        self,
        fname=False,
        number=False,
        country=False,
        force_format="WHATSAPP",
        raise_exception=False,
    ):
        self.ensure_one()
        raw_num = number
        if not raw_num and fname and fname in self._fields:
            raw_num = self[fname]
        if not raw_num:
            for candidate in ("mobile", "phone", "whatsapp_number"):
                if candidate in self._fields and self[candidate]:
                    raw_num = self[candidate]
                    break
        if not country:
            if "country_id" in self._fields and self.country_id:
                country = self.country_id
            elif "partner_id" in self._fields and self.partner_id and self.partner_id.country_id:
                country = self.partner_id.country_id
            else:
                country = self.env.company.country_id
        return format_wa_phone(
            raw_num,
            country=country,
            force_format=force_format,
            raise_exception=raise_exception,
        )

    def _whatsapp_get_portal_url(self):
        self.ensure_one()
        if hasattr(self, "get_portal_url"):
            base = self.get_base_url().rstrip("/")
            return f"{base}{self.get_portal_url()}"
        if "access_url" in self._fields and self.access_url:
            base = self.get_base_url().rstrip("/")
            return f"{base}{self.access_url}"
        return self.get_base_url()

    def _whatsapp_get_responsible(
        self, related_message=False, related_record=False, whatsapp_account=False
    ):
        target = related_record or self
        users = self.env["res.users"]
        if target and hasattr(target, "_fields"):
            if "user_id" in target._fields and target.user_id:
                users |= target.user_id
            if "user_ids" in target._fields and target.user_ids:
                users |= target.user_ids
        if related_message and related_message.author_id:
            users |= related_message.author_id.user_ids
        if not users and target and hasattr(target, "create_uid") and target.create_uid:
            users |= target.create_uid
        if not users and target and hasattr(target, "write_uid") and target.write_uid:
            users |= target.write_uid
        if not users and whatsapp_account:
            users |= whatsapp_account.notify_user_ids
        root_id = self.env.ref("base.user_root").id
        active_internal = users.filtered(lambda u: u.active and not u.share and u.id != root_id)
        if not active_internal and whatsapp_account:
            active_internal = whatsapp_account.notify_user_ids.filtered(
                lambda u: u.active and not u.share and u.id != root_id
            )
        return active_internal

    @api.model
    def _wa_get_safe_phone_fields(self):
        return [
            fname
            for fname in ("phone", "mobile", "whatsapp_number", "work_phone")
            if fname in self._fields
        ]

    @api.model
    def _get_whatsapp_safe_fields(self):
        safe = set()
        for fname in ("name", "display_name", "email", "phone", "mobile", "ref", "website"):
            if fname in self._fields:
                safe.add(fname)
        return safe
