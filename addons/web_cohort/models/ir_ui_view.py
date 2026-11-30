# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models
from odoo.exceptions import ValidationError
from odoo.tools import view_validation

ALLOWED_MODES = frozenset({"retention", "churn"})
ALLOWED_TIMELINES = frozenset({"forward", "backward"})
ALLOWED_INTERVALS = frozenset({"day", "week", "month", "quarter", "year"})
ALLOWED_ROOT_ATTRS = frozenset(
    {
        "string",
        "date_start",
        "date_stop",
        "disable_linking",
        "mode",
        "timeline",
        "interval",
        "measure",
        "sample",
        "js_class",
        "dialog_size",
        "class",
    }
)
ALLOWED_FIELD_ATTRS = frozenset(
    {
        "name",
        "string",
        "invisible",
        "groups",
        "widget",
        "position",
        "type",
    }
)


@view_validation.validate("cohort")
def validate_cohort_schema(arch, **kwargs):
    """Validate <cohort> view architecture against Cohort framework rules."""
    if arch.tag != "cohort":
        return False
    for req in ("string", "date_start", "date_stop"):
        if not arch.get(req):
            return False
    for attr_name in arch.attrib:
        if attr_name.startswith("__"):
            continue
        if attr_name not in ALLOWED_ROOT_ATTRS:
            return False
    mode = arch.get("mode")
    if mode and mode not in ALLOWED_MODES:
        return False
    timeline = arch.get("timeline")
    if timeline and timeline not in ALLOWED_TIMELINES:
        return False
    interval = arch.get("interval")
    if interval and interval not in ALLOWED_INTERVALS:
        return False
    for child in arch:
        if child.tag != "field":
            return False
        if not child.get("name"):
            return False
        for attr_name in child.attrib:
            if attr_name not in ALLOWED_FIELD_ATTRS:
                return False
    return True


class IrUiView(models.Model):
    _inherit = "ir.ui.view"

    type = fields.Selection(selection_add=[("cohort", "Cohort")])

    def _get_view_info(self):
        return {"cohort": {"icon": "oi_view-cohort"}} | super()._get_view_info()

    def _postprocess_tag_cohort(self, node, name_manager, node_info):
        for attr in ("date_start", "date_stop"):
            raw_field = node.get(attr)
            if raw_field:
                root_fname = raw_field.split(".", 1)[0]
                name_manager.has_field(node, root_fname, node_info)
        measure = node.get("measure")
        if measure and measure != "__count":
            name_manager.has_field(node, measure, node_info)

    def _validate_tag_cohort(self, node, name_manager, node_info):
        if node.tag != "cohort":
            return
        for required_attr in ("string", "date_start", "date_stop"):
            if not node.get(required_attr):
                raise ValidationError(
                    self.env._(
                        "Cohort view definition requires the '%s' attribute.",
                        required_attr,
                    )
                )
        for attr_name in node.attrib:
            if attr_name.startswith("__"):
                continue
            if attr_name not in ALLOWED_ROOT_ATTRS:
                raise ValidationError(
                    self.env._("Unsupported attribute '%s' on <cohort> view.", attr_name)
                )
        mode = node.get("mode")
        if mode and mode not in ALLOWED_MODES:
            raise ValidationError(
                self.env._(
                    "Invalid cohort mode '%s'; expected one of: retention, churn.",
                    mode,
                )
            )
        timeline = node.get("timeline")
        if timeline and timeline not in ALLOWED_TIMELINES:
            raise ValidationError(
                self.env._(
                    "Invalid cohort timeline '%s'; expected one of: forward, backward.",
                    timeline,
                )
            )
        interval = node.get("interval")
        if interval and interval not in ALLOWED_INTERVALS:
            raise ValidationError(
                self.env._(
                    "Invalid cohort interval '%s'; expected day, week, month, quarter, or year.",
                    interval,
                )
            )
        for child in node:
            if child.tag != "field":
                raise ValidationError(
                    self.env._(
                        "Only <field> elements are allowed directly inside <cohort>, found <%s>.",
                        child.tag,
                    )
                )
            if not child.get("name"):
                raise ValidationError(
                    self.env._("<field> inside <cohort> must define a 'name' attribute.")
                )
