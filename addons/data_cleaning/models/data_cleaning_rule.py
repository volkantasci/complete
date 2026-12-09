# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import html
import re

from odoo import _, api, fields, models
from odoo.addons.phone_validation.tools import phone_validation as pv_tools
from odoo.exceptions import ValidationError

ACTION_LABELS = {
    "trim_all": "Trim All Spaces",
    "trim_superfluous": "Trim Superfluous Spaces",
    "case_first": "First Letters to Uppercase",
    "case_upper": "All Uppercase",
    "case_lower": "All Lowercase",
    "phone": "Format Phone",
    "html": "Scrap HTML",
}
_WORD_START_RE = re.compile(r"(^|[\s\-_/])(\w)", re.UNICODE)


def _format_case_first(text):
    return _WORD_START_RE.sub(lambda m: m.group(1) + m.group(2).upper(), text.lower())


def _format_phone_offline(raw_number, country):
    try:
        import phonenumbers  # noqa: F401
    except ImportError:
        digits = re.sub(r"\D+", "", raw_number)
        if not digits or not country.phone_code:
            return raw_number
        stripped = raw_number.strip()
        cc = str(country.phone_code)
        if stripped.startswith("+") and (cc != "1" or not digits.startswith(cc)):
            return raw_number
        national = (
            digits[len(cc) :] if stripped.startswith("+") and digits.startswith(cc) else digits
        )
        if cc == "1" and len(national) == 10:
            return f"+1 {national[:3]}-{national[3:6]}-{national[6:]}"
        if 6 <= len(national) <= 14:
            return f"+{cc} {national}"
        return raw_number
    formatted = pv_tools.phone_format(
        raw_number,
        country.code,
        country.phone_code,
        force_format="INTERNATIONAL",
        raise_exception=False,
    )
    return formatted or raw_number


def apply_cleaning_rules(value, rules, country=None):
    if value in (False, None, ""):
        return value or ""
    result = str(value)
    for rule in rules.sorted("sequence"):
        code = rule.action_technical
        if code == "trim_all":
            result = re.sub(r"\s+", "", result)
        elif code == "trim_superfluous":
            result = re.sub(r"\s+", " ", result).strip()
        elif code == "case_first":
            result = _format_case_first(result)
        elif code == "case_upper":
            result = result.upper()
        elif code == "case_lower":
            result = result.lower()
        elif code == "html":
            plain = re.sub(r"<[^>]+>", "", html.unescape(result))
            result = re.sub(r"[ \t]+", " ", plain).strip()
        elif code == "phone" and country and country.code:
            result = _format_phone_offline(result, country)
    return result


class DcRule(models.Model):
    _name = "data_cleaning.rule"
    _description = "Field Cleaning Rule Line"
    _order = "sequence, id"

    name = fields.Char(string="Field Technical Name", related="field_id.name")
    cleaning_model_id = fields.Many2one(
        comodel_name="data_cleaning.model",
        string="Cleaning Model",
        required=True,
        index=True,
        ondelete="cascade",
    )
    res_model_id = fields.Many2one(
        comodel_name="ir.model",
        string="Model",
        related="cleaning_model_id.res_model_id",
        store=True,
        readonly=True,
    )
    res_model_name = fields.Char(
        string="Model Name",
        related="cleaning_model_id.res_model_name",
        store=True,
        readonly=True,
    )
    field_id = fields.Many2one(
        comodel_name="ir.model.fields",
        string="Field To Clean",
        required=True,
        ondelete="cascade",
        domain=(
            "[('model_id', '=', res_model_id), ('store', '=', True), "
            "('ttype', 'in', ('char', 'text', 'html'))]"
        ),
    )
    action = fields.Selection(
        selection=[
            ("trim", "Trim Spaces"),
            ("case", "Set Type Case"),
            ("phone", "Format Phone"),
            ("html", "Scrap HTML"),
        ],
        string="Action",
        required=True,
        default="trim",
    )
    action_trim = fields.Selection(
        selection=[("all", "All Spaces"), ("superfluous", "Superfluous Spaces")],
        string="Trim",
        default="all",
    )
    action_case = fields.Selection(
        selection=[
            ("first", "First Letters to Uppercase"),
            ("upper", "All Uppercase"),
            ("lower", "All Lowercase"),
        ],
        string="Case",
        default="first",
    )
    action_technical = fields.Char(string="Technical Action", compute="_compute_action_meta")
    action_display = fields.Char(string="Action Label", compute="_compute_action_meta")
    sequence = fields.Integer(string="Sequence", default=1)

    @api.depends("action", "action_trim", "action_case")
    def _compute_action_meta(self):
        for rule in self:
            if rule.action == "trim":
                key = f"trim_{rule.action_trim or 'all'}"
            elif rule.action == "case":
                key = f"case_{rule.action_case or 'first'}"
            else:
                key = rule.action or ""
            rule.action_technical = key
            rule.action_display = ACTION_LABELS.get(key, key)

    @api.onchange("action")
    def _onchange_action(self):
        if self.action == "phone":
            try:
                import phonenumbers  # noqa: F401
            except ImportError as exc:
                raise ValidationError(
                    _(
                        "Phone number formatting requires the Python 'phonenumbers' package "
                        "to be installed."
                    )
                ) from exc
