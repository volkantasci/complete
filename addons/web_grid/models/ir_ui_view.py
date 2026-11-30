# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from lxml import etree
from odoo import fields, models

_GRID_ROOT_ATTRS = frozenset(
    {
        "__validate__",
        "string",
        "editable",
        "create_inline",
        "display_empty",
        "barchart_total",
        "hide_line_total",
        "hide_column_total",
        "form_view_id",
        "action",
        "type",
        "sample",
        "js_class",
        "create",
        "edit",
        "delete",
        "class",
    }
)
_GRID_SPANS = frozenset({"day", "week", "month", "year"})
_GRID_STEPS = frozenset({"day", "month"})


class IrUiView(models.Model):
    _inherit = "ir.ui.view"

    type = fields.Selection(selection_add=[("grid", "Grid")])

    def _get_view_info(self):
        info = super()._get_view_info()
        info["grid"] = {"icon": "grid_view"}
        return info

    def _validate_tag_grid(self, node, name_manager, node_info):
        if not node_info.get("validate"):
            return
        unknown_root = set(node.attrib) - _GRID_ROOT_ATTRS
        if unknown_root:
            self._raise_view_error(
                self.env._(
                    "Unsupported attributes on <grid> root element: %s.",
                    ", ".join(sorted(unknown_root)),
                ),
                node,
            )

        has_col = False
        has_measure = False
        for child in node.iterchildren(tag=etree.Element):
            if child.tag == "button":
                continue
            if child.tag != "field":
                self._raise_view_error(
                    self.env._(
                        "A grid view only accepts <field> and <button> children, not <%s>.",
                        child.tag,
                    ),
                    child,
                )
            ftype = child.get("type", "row")
            if ftype not in ("row", "col", "measure", "readonly"):
                self._raise_view_error(
                    self.env._("Invalid grid field type '%s'.", ftype),
                    child,
                )
            if ftype == "col":
                has_col = True
                for sub in child.iterchildren(tag=etree.Element):
                    if sub.tag != "range":
                        self._raise_view_error(
                            self.env._(
                                "Column field in grid view only accepts <range> elements, "
                        "not <%s>.",
                                sub.tag,
                            ),
                            sub,
                        )
                    span = sub.get("span")
                    step = sub.get("step")
                    if span and span not in _GRID_SPANS:
                        self._raise_view_error(
                            self.env._("Unsupported grid range span '%s'.", span),
                            sub,
                        )
                    if step and step not in _GRID_STEPS:
                        self._raise_view_error(
                            self.env._("Unsupported grid range step '%s'.", step),
                            sub,
                        )
            elif ftype == "measure":
                has_measure = True

        if not has_col:
            self._raise_view_error(
                self.env._("A grid view must define a column field (type='col')."),
                node,
            )
        if not has_measure:
            self._raise_view_error(
                self.env._("A grid view must define a measure field (type='measure')."),
                node,
            )

    def unlink(self):
        grid_views = self.filtered(lambda v: v.type == "grid")
        models_affected = set(grid_views.mapped("model"))
        view_ids = grid_views.ids
        res = super().unlink()
        if view_ids:
            ActView = self.env["ir.actions.act_window.view"].sudo()
            orphans = ActView.search([("view_id", "in", view_ids), ("view_mode", "=", "grid")])
            if orphans:
                orphans.unlink()
        for model_name in models_affected:
            remaining = self.sudo().search_count(
                [("model", "=", model_name), ("type", "=", "grid")]
            )
            if remaining:
                continue
            actions = (
                self.env["ir.actions.act_window"]
                .sudo()
                .search([("res_model", "=", model_name), ("view_mode", "ilike", "grid")])
            )
            for act in actions:
                modes = [
                    m.strip()
                    for m in (act.view_mode or "").split(",")
                    if m.strip() and m.strip() != "grid"
                ]
                act.view_mode = ",".join(modes) if modes else "list,form"
                act.view_ids.filtered(lambda av: av.view_mode == "grid").unlink()
        return res
