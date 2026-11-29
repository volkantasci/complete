# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from lxml import etree
from odoo import _, fields, models

_MAP_ROOT_ATTRS = frozenset({
    "__validate__",
    "string",
    "res_partner",
    "default_order",
    "routing",
    "panel_title",
    "hide_name",
    "hide_address",
    "hide_title",
    "limit",
    "sample",
    "class",
    "js_class",
})


class IrUiView(models.Model):
    _inherit = "ir.ui.view"

    type = fields.Selection(selection_add=[("map", "Map")])

    def _get_view_info(self):
        info = super()._get_view_info()
        info["map"] = {"icon": "map"}
        return info

    def _validate_tag_map(self, node, name_manager, node_info):
        if not node_info["validate"]:
            return
        unknown = set(node.attrib) - _MAP_ROOT_ATTRS
        if unknown:
            self._raise_view_error(
                _("Unknown attributes on <map>: %s", ", ".join(sorted(unknown))),
                node,
            )
        for child in node.iterchildren(tag=etree.Element):
            if child.tag not in ("field", "marker-popup"):
                self._raise_view_error(
                    _("A <map> view only accepts <field> and <marker-popup>, not <%s>.",
                      child.tag),
                    child,
                )
