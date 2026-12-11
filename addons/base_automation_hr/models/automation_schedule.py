# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from odoo import api, fields, models

_DAY_UNIT = "day"
_USER_FIELD_FILTER = (
    "[('model_id', '=', model_id), ('ttype', '=', 'many2one'), ('relation', '=', 'res.users')]"
)


def _lookup_employee_contract_calendar(rule, target_record):
    """Return the active contract version calendar for the user stored on target_record."""
    if not rule or rule.trg_date_range_type != _DAY_UNIT:
        return False
    user_field = rule.trg_date_resource_field_id
    if not user_field or not target_record or user_field.name not in target_record._fields:
        return False
    owner_user = target_record.sudo()[user_field.name]
    if not owner_user or len(owner_user) != 1 or owner_user._name != "res.users":
        return False
    worker = owner_user.employee_id[:1]
    if not worker:
        return False
    active_contract = worker.current_version_id or worker.version_id
    schedule = active_contract.resource_calendar_id if active_contract else False
    return schedule or worker.resource_calendar_id or False


class AutomationRuleEmployeeSchedule(models.Model):
    _inherit = "base.automation"

    trg_date_resource_field_id = fields.Many2one(
        comodel_name="ir.model.fields",
        string="Use employee work schedule",
        domain=_USER_FIELD_FILTER,
        ondelete="set null",
        help="Apply the working schedule from the referenced user's active contract version.",
    )

    @api.onchange("model_id")
    def _reset_employee_schedule_field_on_model_change(self):
        for rule in self:
            if (
                rule.trg_date_resource_field_id
                and rule.trg_date_resource_field_id.model_id != rule.model_id
            ):
                rule.trg_date_resource_field_id = False

    def _get_calendar(self, automation, record):
        employee_calendar = _lookup_employee_contract_calendar(automation, record)
        if employee_calendar:
            return employee_calendar
        return super()._get_calendar(automation, record)
