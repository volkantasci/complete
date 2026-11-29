# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from lxml import etree
from odoo import _, fields, models

_COHORT_ROOT_ATTRS = frozenset({
    "__validate__",
    "string",
    "date_start",
    "date_stop",
    "interval",
    "mode",
    "timeline",
    "measure",
    "disable_linking",
    "sample",
    "class",
    "js_class",
})
_COHORT_INTERVALS = frozenset({"day", "week", "month", "year"})
_COHORT_MODES = frozenset({"retention", "churn"})
_COHORT_TIMELINES = frozenset({"forward", "backward"})


class IrUiView(models.Model):
    _inherit = "ir.ui.view"

    type = fields.Selection(selection_add=[("cohort", "Cohort")])

    def _get_view_info(self):
        info = super()._get_view_info()
        info["cohort"] = {"icon": "view_column"}
        return info

    def _validate_tag_cohort(self, node, name_manager, node_info):
        if not node_info["validate"]:
            return
        unknown = set(node.attrib) - _COHORT_ROOT_ATTRS
        if unknown:
            self._raise_view_error(
                _("Unknown attributes on <cohort>: %s", ", ".join(sorted(unknown))),
                node,
            )
        if not node.get("date_start"):
            self._raise_view_error(_("A <cohort> view requires a date_start attribute."), node)
        if not node.get("date_stop"):
            self._raise_view_error(_("A <cohort> view requires a date_stop attribute."), node)
        interval = node.get("interval", "month")
        if interval not in _COHORT_INTERVALS:
            self._raise_view_error(
                _("Invalid cohort interval '%s'; expected day, week, month, or year.", interval),
                node,
            )
        mode = node.get("mode", "retention")
        if mode not in _COHORT_MODES:
            self._raise_view_error(
                _("Invalid cohort mode '%s'; expected retention or churn.", mode), node
            )
        timeline = node.get("timeline", "forward")
        if timeline not in _COHORT_TIMELINES:
            self._raise_view_error(
                _("Invalid cohort timeline '%s'; expected forward or backward.", timeline), node
            )
        for child in node.iterchildren(tag=etree.Element):
            if child.tag != "field":
                self._raise_view_error(
                    _("A <cohort> view only accepts <field> elements, not <%s>.", child.tag),
                    child,
                )
