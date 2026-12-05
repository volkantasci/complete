# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import re

from odoo import api, fields, models
from odoo.addons.phone_validation.tools import phone_validation

try:
    import phonenumbers
except ImportError:
    phonenumbers = None

NON_DIGIT_RE = re.compile(r"\D+")


class VoipPhoneCountryMixin(models.AbstractModel):
    _name = "voip.phone.country.mixin"
    _description = "Phone Number Country Resolution Mixin"

    phone_country_id = fields.Many2one(
        comodel_name="res.country",
        string="Phone Country",
        compute="_compute_phone_country_id",
    )

    def _phone_get_number_fields(self):
        """Return candidate phone field names ordered by priority."""
        for candidate in ("phone_number", "phone"):
            if candidate in self._fields:
                return [candidate]
        return []

    def _get_primary_phone_value(self):
        self.ensure_one()
        number_fields = list(self._phone_get_number_fields())
        prioritized = []
        for fname in number_fields:
            san = f"{fname}_sanitized"
            if san in self._fields:
                prioritized.append(san)
            if fname in self._fields:
                prioritized.append(fname)
        for fname in prioritized:
            val = self[fname]
            if val:
                return str(val).strip()
        return ""

    def _resolve_iso_for_phone_number(self, raw_num):
        """Resolve an ISO alpha-2 country code from an international or demo phone number."""
        if not raw_num:
            return ""
        iso = phone_validation.phone_get_country_code_for_number(raw_num) or ""
        if iso:
            return iso.upper()

        normalized = str(raw_num).strip()
        if normalized.startswith("00"):
            normalized = "+" + normalized[2:]
        if not normalized.startswith("+"):
            return ""

        if phonenumbers is not None:
            try:
                parsed = phonenumbers.parse(normalized, None)
                region = phonenumbers.region_code_for_number(parsed)
                if not region and parsed.country_code:
                    region = phonenumbers.region_code_for_country_code(parsed.country_code)
                if region and region != "001":
                    return region.upper()
            except phonenumbers.NumberParseException:
                pass

        digits = NON_DIGIT_RE.sub("", normalized)
        if not digits:
            return ""
        Country = self.env["res.country"].sudo()
        for prefix_len in (3, 2, 1):
            if len(digits) < prefix_len:
                continue
            code_int = int(digits[:prefix_len])
            matches = Country.search([("phone_code", "=", code_int)], order="code asc")
            if matches:
                if code_int == 1:
                    us = matches.filtered(lambda c: c.code == "US")
                    if us:
                        return "US"
                return matches[0].code.upper()
        return ""

    @api.depends(lambda self: self._phone_country_depends_fields())
    def _compute_phone_country_id(self):
        Country = self.env["res.country"].sudo()
        code_map = {}
        raw_codes = {}
        for rec in self:
            raw_num = rec._get_primary_phone_value()
            raw_codes[rec.id] = rec._resolve_iso_for_phone_number(raw_num) if raw_num else ""
        needed = {c for c in raw_codes.values() if c}
        if needed:
            for ctry in Country.search([("code", "in", list(needed))]):
                code_map[ctry.code.upper()] = ctry.id
        for rec in self:
            iso = raw_codes.get(rec.id, "")
            rec.phone_country_id = code_map.get(iso, False)

    @api.model
    def _phone_country_depends_fields(self):
        deps = []
        for fname in self._phone_get_number_fields():
            if fname in self._fields:
                deps.append(fname)
            san = f"{fname}_sanitized"
            if san in self._fields:
                deps.append(san)
        return deps
