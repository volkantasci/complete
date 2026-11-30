# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models
from odoo.exceptions import ValidationError
from odoo.tools import view_validation

ALLOWED_ROUTING = frozenset({"optimized", "ordered"})
ALLOWED_MAP_ATTRS = frozenset(
    {
        "res_partner",
        "string",
        "default_order",
        "default_group_by",
        "routing",
        "hide_name",
        "hide_address",
        "hide_title",
        "panel_title",
        "limit",
        "js_class",
        "dialog_size",
        "create",
        "edit",
        "delete",
        "sample",
        "class",
    }
)
ALLOWED_TOP_CHILDREN = frozenset({"field", "popover"})
ALLOWED_POPOVER_CHILDREN = frozenset({"field", "templates"})


def _check_map_node(arch):
    if arch.tag != "map":
        return "Root element must be <map>."
    for attr_name in arch.attrib:
        if attr_name.startswith("__"):
            continue
        if attr_name not in ALLOWED_MAP_ATTRS:
            return f"Unsupported attribute '{attr_name}' on <map> view."
    routing = arch.get("routing")
    if routing and routing not in ALLOWED_ROUTING:
        return f"Invalid routing value '{routing}'; expected 'optimized' or 'ordered'."
    limit_raw = arch.get("limit")
    if limit_raw is not None:
        try:
            if int(limit_raw) <= 0:
                return "Attribute 'limit' on <map> must be a positive integer."
        except ValueError:
            return "Attribute 'limit' on <map> must be a positive integer."
    popover_count = 0
    for child in arch:
        if child.tag not in ALLOWED_TOP_CHILDREN:
            return f"Unsupported child element <{child.tag}> inside <map>."
        if child.tag == "field" and not child.get("name"):
            return "<field> inside <map> must specify a 'name' attribute."
        if child.tag == "popover":
            popover_count += 1
            if popover_count > 1:
                return "At most one <popover> element is permitted inside a <map> view."
            for pchild in child:
                if pchild.tag not in ALLOWED_POPOVER_CHILDREN:
                    return f"Unsupported child <{pchild.tag}> inside <popover>."
                if pchild.tag == "field" and not pchild.get("name"):
                    return "<field> inside <popover> must specify a 'name' attribute."
    return None


@view_validation.validate("map")
def validate_map_schema(arch, **kwargs):
    """Validate <map> architecture per Map View framework rules."""
    return _check_map_node(arch) is None


class IrUiView(models.Model):
    _inherit = "ir.ui.view"

    type = fields.Selection(selection_add=[("map", "Map")])

    def _is_qweb_based_view(self, view_type):
        return view_type == "map" or super()._is_qweb_based_view(view_type)

    def _get_view_info(self):
        return {"map": {"icon": "location_on"}} | super()._get_view_info()

    def _postprocess_tag_map(self, node, name_manager, node_info):
        res_partner = node.get("res_partner")
        if res_partner and res_partner != "id":
            name_manager.has_field(node, res_partner, node_info)

    def _validate_tag_map(self, node, name_manager, node_info):
        err = _check_map_node(node)
        if err:
            raise ValidationError(self.env._(err))
