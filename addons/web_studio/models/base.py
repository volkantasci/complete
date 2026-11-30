# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import re
import uuid

from odoo import api, models


def _clean_identifier_fragment(raw_label):
    slug = re.sub(r"[^a-z0-9]+", "_", (raw_label or "item").lower()).strip("_")
    return slug[:40] or "item"


class BaseStudioExtension(models.AbstractModel):
    _inherit = "base"

    def create_studio_model_data(self, name):
        """Ensure every record in self has a Studio-flagged ir.model.data row.

        Standard records edited under Studio are locked with ``noupdate=True``
        so future module upgrades preserve user edits. Newly created records
        receive generated XML IDs owned by ``studio_customization``.
        """
        imd_model = self.env["ir.model.data"].sudo()
        studio_mod = self.env["ir.module.module"].sudo().get_studio_module()
        module_key = studio_mod.name

        for rec in self:
            existing = imd_model.search(
                [("model", "=", rec._name), ("res_id", "=", rec.id)],
                limit=1,
            )
            if existing:
                patch = {}
                if not existing.studio:
                    patch["studio"] = True
                if not existing.noupdate:
                    patch["noupdate"] = True
                if patch:
                    existing.write(patch)
                continue

            model_frag = rec._name.replace(".", "_")
            label_frag = _clean_identifier_fragment(name or getattr(rec, "name", ""))
            short_uid = uuid.uuid4().hex[:8]
            xml_name = f"studio_{model_frag}_{label_frag}_{short_uid}"
            imd_model.create(
                {
                    "name": xml_name,
                    "module": module_key,
                    "model": rec._name,
                    "res_id": rec.id,
                    "noupdate": True,
                    "studio": True,
                }
            )

    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options=options)
        models_dict = res.get("models")
        if not models_dict or "studio.approval.rule" not in self.env:
            return res

        model_names = list(models_dict.keys())
        approval_model = self.env["studio.approval.rule"].sudo()
        grouped = approval_model._read_group(
            [("active", "=", True), ("model_name", "in", model_names)],
            ["model_name"],
        )
        models_with_rules = {row[0] for row in grouped}
        for mname, mdata in models_dict.items():
            if isinstance(mdata, dict):
                mdata["has_approval_rules"] = mname in models_with_rules
        return res

    @api.model
    def _get_view_cache_key(self, view_id=None, view_type="form", **options):
        key = super()._get_view_cache_key(view_id=view_id, view_type=view_type, **options)
        return key + (
            bool(self.env.context.get("studio")),
            bool(self.env.context.get("no_address_format")),
        )

    @api.model
    def _get_view_field_attributes(self):
        attrs = list(super()._get_view_field_attributes())
        if "manual" not in attrs:
            attrs.append("manual")
        return attrs

    @api.model
    def fields_get(self, allfields=None, attributes=None):
        if self.env.context.get("studio") and self.env.is_system():
            return super(BaseStudioExtension, self.sudo()).fields_get(
                allfields=allfields, attributes=attributes
            )
        return super().fields_get(allfields=allfields, attributes=attributes)
