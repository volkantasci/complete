# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Lifecycle hooks for the core Payroll application."""  #

import json
import logging
from datetime import date

from odoo import Command

_logger = logging.getLogger(__name__)  #

_DEPARTURE_ACCESS_PARAM = "hr_payroll.departure_access_original"  #
_DEPARTURE_ACTION_PARAM = "hr_payroll.departure_action_original_groups"  #


def _get_departure_records(env):  #
    """Return the Community departure access right and action, when present."""  #
    access = env.ref("hr.access_hr_employee_departure", raise_if_not_found=False)  #
    action = env.ref("hr.action_hr_employee_departure", raise_if_not_found=False)  #
    return access, action


def _snapshot_access(access):
    """Capture the current state of an access record before parking it."""  #
    if access._name == "ir.access":  #
        return {"model": "ir.access", "active": access.active}  #
    return {
        "model": access._name,
        "perm_read": access.perm_read,  #
        "perm_write": access.perm_write,  #
        "perm_create": access.perm_create,  #
        "perm_unlink": access.perm_unlink,  #
    }


def _restore_access(access, snapshot):  #
    """Re-apply a captured access snapshot, ignoring unknown fields."""  #
    model = snapshot.get("model")
    if model == "ir.access":
        access.write({"active": snapshot.get("active", True)})  #
        return
    fields = {
        key: snapshot[key]
        for key in ("perm_read", "perm_write", "perm_create", "perm_unlink")  #
        if key in snapshot
    }
    access.write(fields)


def _post_init_hook(env) -> None:  #
    """Seed payroll configurations and take over departure access control."""  #
    # Every company gets an initial effective-dated payroll configuration.  #
    config_model = env["payroll.config.settings"].sudo()  #
    today = date.today()
    companies = env["res.company"].sudo().search([])  #
    known = {row["company_id"][0] for row in config_model.search_read([], ["company_id"])}  #
    for company in companies:
        if company.id not in known:
            config_model.create({"company_id": company.id, "date_version": today})  #
    # Payroll takes over the departure feature: park the Community access and  #
    # keep the departure action for payroll administrators only.  #
    access, action = _get_departure_records(env)  #
    if access:
        env["ir.config_parameter"].sudo().set_str(  #
            _DEPARTURE_ACCESS_PARAM, json.dumps(_snapshot_access(access))  #
        )
        if access._name == "ir.access":  #
            access.write({"active": False})  #
        else:
            access.write({
                "perm_read": False,
                "perm_write": False,
                "perm_create": False,
                "perm_unlink": False,
            })
    if action:
        env["ir.config_parameter"].sudo().set_str(  #
            _DEPARTURE_ACTION_PARAM, json.dumps(action.group_ids.ids)  #
        )
        payroll_manager = env.ref("hr_payroll.group_hr_payroll_manager")  #
        action.write({"group_ids": [Command.set([payroll_manager.id])]})  #
    env["hr.payslip"]._record_initial_data_hashes()  #
    _logger.info("hr_payroll: post-install configuration completed.")  #


def uninstall_hook(env) -> None:  #
    """Restore the Community departure access rights captured on install."""  #
    icp = env["ir.config_parameter"].sudo()  #
    access, action = _get_departure_records(env)  #
    raw_access = icp.get_str(_DEPARTURE_ACCESS_PARAM)  #
    if access and raw_access:
        _restore_access(access, json.loads(raw_access))  #
        icp.search([("key", "=", _DEPARTURE_ACCESS_PARAM)]).unlink()  #
    raw_action = icp.get_str(_DEPARTURE_ACTION_PARAM)  #
    if action and raw_action:
        group_ids = json.loads(raw_action)  #
        hr_user = env.ref("hr.group_hr_user", raise_if_not_found=False)  #
        if hr_user and hr_user.id not in group_ids:  #
            group_ids.append(hr_user.id)
        action.write({"group_ids": [Command.set(group_ids)]})  #
        icp.search([("key", "=", _DEPARTURE_ACTION_PARAM)]).unlink()  #
