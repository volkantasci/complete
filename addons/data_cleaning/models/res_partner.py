# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime

from odoo import _, api, models

from .data_merge_group import _stringify_field_value


class DmResPartner(models.Model):
    _inherit = "res.partner"
    _disable_data_merge = True

    @api.model
    def _elect_method(self, records):
        return records.sorted(
            key=lambda p: (0 if p.active else 1, p.create_date or datetime.max, p.id)
        )[:1]

    @api.model
    def _has_hashed_journal_items(self, partners):
        if "account.move.line" not in self.env or "account.move" not in self.env:
            return False
        if "inalterable_hash" not in self.env["account.move"]._fields:
            return False
        return bool(
            self.env["account.move.line"]
            .sudo()
            .search_count(
                [
                    ("partner_id", "in", partners.ids),
                    ("move_id.state", "=", "posted"),
                    ("move_id.inalterable_hash", "not in", (False, "")),
                ]
            )
        )

    @api.model
    def _merge_method(self, destination, source):
        if not source:
            return {"records_merged": 0, "post_merge": False}
        if self._has_hashed_journal_items(source):
            return {
                "error": _(
                    "Contacts tied to posted accounting entries protected by an inalterable hash "
                    "cannot be merged."
                )
            }
        wizard = (
            self.env["base.partner.merge.automatic.wizard"].sudo().with_context(active_test=False)
        )
        src_list = list(source.ids)
        for offset in range(0, len(src_list), 2):
            chunk = src_list[offset : offset + 2]
            wizard._merge([destination.id, *chunk], dst_partner=destination, extra_checks=False)
        return {"records_merged": len(src_list), "post_merge": False, "log_chatter": False}

    @api.model
    def _get_merge_result_values(self, destination, source):
        wizard = self.env["base.partner.merge.automatic.wizard"].sudo()
        merged = wizard._merge_values(source, destination).get("values", {})
        labeled = {}
        for fname, raw in merged.items():
            fld = self._fields.get(fname)
            if not fld:
                continue
            caption = fld.string or fname
            if raw in (False, None, ""):
                labeled[caption] = ""
            elif fld.type == "many2one" and isinstance(raw, int):
                labeled[caption] = self.env[fld.comodel_name].sudo().browse(raw).display_name or ""
            elif fld.type == "selection":
                sel = fld._description_selection(self.env)
                labeled[caption] = str(dict(sel or ()).get(raw, raw))
            elif fld.type == "boolean":
                labeled[caption] = _("Yes") if raw else _("No")
            else:
                labeled[caption] = str(raw)
        for fname, fld in self._fields.items():
            caption = fld.string or fname
            if (
                caption not in labeled
                and fld.store
                and fld.type
                not in ("binary", "one2many", "many2many", "properties", "properties_definition")
                and fname in destination._fields
            ):
                m_val = _stringify_field_value(destination, fname)
                if m_val:
                    labeled[caption] = m_val
        return labeled
