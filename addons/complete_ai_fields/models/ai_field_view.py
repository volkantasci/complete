# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Inject a Generate-with-AI button into the form views of models with AI fields."""

from __future__ import annotations

import json
import logging

from lxml import etree
from odoo import models

_logger = logging.getLogger(__name__)


class CompleteAiFieldView(models.Model):
    _inherit = "complete.ai.field"

    def _find_view_configs(self, model_name: str):
        """Return active configurations for *model_name* the current user may use.

        Configurations that require the 'Use AI Fields' group are hidden from users
        without that group; a failure while reading the table (module being loaded)
        simply hides the button.
        """
        try:
            configs = self.sudo().search(
                [("model_name", "=", model_name), ("active", "=", True)], order="sequence, name, id"
            )
            can_use = self.env.user.has_group("complete_ai_fields.group_ai_fields_user")
            if not can_use:
                configs = configs.filtered(lambda c: not c.require_permission)
            return configs
        except Exception:  # noqa: BLE001 - view rendering must never fail on a missing table
            return self.browse()

    def _inject_button_arch(self, model_name: str, arch, has_mixin: bool = False):
        """Return *arch* with one AI generation button per configuration.

        *arch* may be an lxml element (as returned by _get_view) or an XML string.
        """
        xml = arch
        if isinstance(arch, (str, bytes)):
            try:
                xml = etree.fromstring(arch)
            except etree.XMLSyntaxError:
                return arch
        configs = self._find_view_configs(model_name)
        if not configs:
            return arch
        anchor = xml.find("header")
        if anchor is None:
            anchor = xml.find("sheet")
        if anchor is None:
            return arch
        for config in configs:
            if xml.xpath(f"//button[@data-ai-field-id='{config.id}']"):
                continue
            button = etree.Element("button")
            button.set("name", "action_complete_ai_generate")
            button.set("type", "object")
            button.set("string", config.button_name or config.name)
            button.set("class", "btn-secondary")
            button.set("data-ai-field-id", str(config.id))
            button.set("context", json.dumps({"complete_ai_field_id": config.id}))
            anchor.insert(0, button)
        if isinstance(arch, (str, bytes)):
            return etree.tostring(xml, encoding="unicode")
        return xml


class BaseCompleteAiFieldViewModels(models.AbstractModel):
    _inherit = "base"

    def _get_view_cache_key(self, view_id=None, view_type="form", **options):
        key = super()._get_view_cache_key(view_id=view_id, view_type=view_type, **options)
        if view_type == "form" and self._name not in {"complete.ai.field", "complete.ai.field.log",
                "complete.ai.field.run", "complete.ai.field.wizard"}:
            configs = self.env["complete.ai.field"]._find_view_configs(self._name)
            key = (key, tuple(configs.ids), self.env.user.has_group(
                "complete_ai_fields.group_ai_fields_user"))
        return key

    def _get_view(self, view_id=None, view_type="form", **options):
        arch, view = super()._get_view(view_id=view_id, view_type=view_type, **options)
        if view_type != "form":
            return arch, view
        model_name = self._name
        if model_name in {
            "complete.ai.field",
            "complete.ai.field.log",
            "complete.ai.field.run",
            "complete.ai.field.wizard",
            "ir.ui.view",
        }:
            return arch, view
        configs = self.env["complete.ai.field"]._find_view_configs(model_name)
        if not configs:
            return arch, view
        injected = configs._inject_button_arch(model_name, arch, has_mixin=True)
        return injected, view
