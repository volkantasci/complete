# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import unicodedata

from odoo import api, fields, models

ITU_T9_MAP = str.maketrans(
    "abcdefghijklmnopqrstuvwxyz",
    "22233344455566677778889999",
)

LIGATURE_MAP = {
    "æ": "ae",
    "œ": "oe",
    "ĳ": "ij",
    "ß": "ss",
}


def encode_t9_name(raw_name):
    """Encode partner name per ITU E.161 with leading space for word-prefix matching (R1)."""
    if not raw_name:
        return ""
    lowered = str(raw_name).casefold()
    for lig, exp in LIGATURE_MAP.items():
        if lig in lowered:
            lowered = lowered.replace(lig, exp)
    decomposed = unicodedata.normalize("NFKD", lowered)
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    out = []
    for ch in stripped:
        if "a" <= ch <= "z":
            out.append(ch.translate(ITU_T9_MAP))
        elif "0" <= ch <= "9" or ch == " ":
            out.append(ch)
        else:
            out.append("x")
    return " " + "".join(out)


class ResPartner(models.Model):
    _name = "res.partner"
    _inherit = ["res.partner", "voip.phone.country.mixin", "voip.activity.mixin"]

    t9_name = fields.Char(
        string="T9 Encoded Name",
        compute="_compute_t9_name",
        store=True,
        index=True,
    )

    @api.depends("name")
    def _compute_t9_name(self):
        for partner in self:
            partner.t9_name = encode_t9_name(partner.name)

    def _phone_get_number_fields(self):
        return ["phone"]

    def _store_voip_fields(self):
        items = []
        for p in self:
            ctry = p.phone_country_id or p.country_id
            items.append(
                {
                    "id": p.id,
                    "name": p.name or p.display_name,
                    "display_name": p.display_name,
                    "email": p.email or "",
                    "phone": p.phone or "",
                    "phone_sanitized": p.phone_sanitized if "phone_sanitized" in p._fields else "",
                    "function": p.function or "",
                    "parent_id": p.parent_id.id if p.parent_id else False,
                    "parent_name": p.parent_id.name if p.parent_id else "",
                    "t9_name": p.t9_name or "",
                    "avatar_url": f"/web/image/res.partner/{p.id}/avatar_128",
                    "country_code": ctry.code if ctry else "",
                    "country_flag_url": ctry.image_url if ctry else "",
                    "im_status": p.im_status if hasattr(p, "im_status") else "offline",
                    "is_internal": bool(p.user_ids.filtered(lambda u: not u.share)),
                }
            )
        return items

    @api.model
    def _search_commercial_partners(self, term):
        if not term:
            return self.browse()
        return self.search([("name", "ilike", term), ("is_company", "=", True)], limit=50)

    @api.model
    def get_contacts(
        self,
        offset=0,
        limit=13,
        search_terms="",
        internal_users_first=False,
        prioritized_contacts_limit=3,
    ):
        """Return phone-bearing partners matching name, email, phone, or T9 prefix (R2)."""
        domain = [("phone", "!=", False), ("phone", "!=", "")]
        term = (search_terms or "").strip()
        if term:
            or_parts = [
                ("name", "ilike", term),
                ("parent_id.name", "ilike", term),
                ("email", "ilike", term),
                ("phone", "ilike", term),
            ]
            digits_only = "".join(ch for ch in term if ch.isdigit())
            if digits_only:
                or_parts.append(("t9_name", "ilike", f" {digits_only}"))
                if len(digits_only) >= 3 and "phone_sanitized" in self._fields:
                    or_parts.append(("phone_sanitized", "ilike", digits_only))
            t9_term = encode_t9_name(term).strip()
            if t9_term and t9_term != digits_only:
                or_parts.append(("t9_name", "ilike", f" {t9_term}"))
            if len(or_parts) == 1:
                domain.extend(or_parts)
            else:
                domain.extend(["|"] * (len(or_parts) - 1) + or_parts)

        offset_i = int(offset or 0)
        limit_i = int(limit or 13)
        all_candidates = self.search(domain, order="name asc, id asc", limit=500)
        if not all_candidates:
            return {"contacts": [], "total": 0}

        ordered_ids = []
        seen = set()

        if internal_users_first:
            internal = all_candidates.filtered(
                lambda p: bool(p.user_ids.filtered(lambda u: not u.share))
            )
            for p in internal:
                ordered_ids.append(p.id)
                seen.add(p.id)

        if prioritized_contacts_limit and int(prioritized_contacts_limit) > 0:
            prio_ids = self.env["voip.call"]._get_prioritized_contacts(
                all_candidates.ids, limit=int(prioritized_contacts_limit)
            )
            if internal_users_first:
                # Keep internal users first, then prioritize recent calls among remaining
                for pid in prio_ids:
                    if pid not in seen:
                        ordered_ids.append(pid)
                        seen.add(pid)
            else:
                ordered_ids = [pid for pid in prio_ids if pid not in seen]
                seen.update(ordered_ids)

        for p in all_candidates:
            if p.id not in seen:
                ordered_ids.append(p.id)
                seen.add(p.id)

        page_ids = ordered_ids[offset_i : offset_i + limit_i]
        page_partners = self.browse(page_ids)
        return {
            "contacts": page_partners._store_voip_fields(),
            "total": len(ordered_ids),
        }


class ResCountry(models.Model):
    _inherit = "res.country"

    @api.model
    def _get_country_by_country_code(self, iso):
        if not iso:
            return self.browse()
        return self.sudo().search([("code", "=ilike", str(iso).strip())], limit=1)

    def _store_voip_fields(self):
        return [
            {
                "id": c.id,
                "code": c.code,
                "name": c.name,
                "phone_code": c.phone_code,
                "image_url": c.image_url,
            }
            for c in self
        ]

    @api.model
    def get_voip_countries(self):
        countries = self.sudo().search([("phone_code", "!=", False)], order="name asc")
        return countries._store_voip_fields()
