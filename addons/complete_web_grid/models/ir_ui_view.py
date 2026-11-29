# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from lxml import etree
from odoo import _, fields, models

_GRID_ROOT_ATTRS = frozenset({
    "__validate__",
    "string",
    "editable",
    "create_inline",
    "display_empty",
    "barchart_total",
    "hide_line_total",
    "hide_column_total",
    "default_span",
    "class",
    "js_class",
    "sample",
    "create",
    "edit",
    "delete",
})
_GRID_FIELD_TYPES = frozenset({"row", "col", "measure"})


class IrUiView(models.Model):
    _inherit = "ir.ui.view"

    type = fields.Selection(selection_add=[("grid", "Grid")])

    def _get_view_info(self):
        info = super()._get_view_info()
        info["grid"] = {"icon": "grid_view"}
        return info

    def _validate_tag_grid(self, node, name_manager, node_info):
        if not node_info["validate"]:
            return
        unknown = set(node.attrib) - _GRID_ROOT_ATTRS
        if unknown:
            self._raise_view_error(
                _("Unknown attributes on <grid>: %s", ", ".join(sorted(unknown))),
                node,
            )
        has_col = False
        has_measure = False
        for child in node.iterchildren(tag=etree.Element):
            if child.tag == "field":
                ftype = child.get("type", "row")
                if ftype not in _GRID_FIELD_TYPES:
                    self._raise_view_error(
                        _("Invalid grid field type '%s'; expected row, col, or measure.", ftype),
                        child,
                    )
                if ftype == "col":
                    has_col = True
                elif ftype == "measure":
                    has_measure = True
            elif child.tag not in ("button", "range"):
                self._raise_view_error(
                    _("A <grid> view only accepts <field>, <range>, and <button>, not <%s>.",
                      child.tag),
                    child,
                )
        if not has_col:
            self._raise_view_error(
                _("A <grid> view requires one <field type='col'/> element."), node
            )
        if not has_measure:
            self._raise_view_error(
                _("A <grid> view requires one <field type='measure'/> element."), node
            )
