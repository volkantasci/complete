# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import threading
from collections import defaultdict

from odoo import Command, api, fields, models
from odoo.http import request

_SF_SESSION_LOCK = threading.Lock()
_SF_SESSION_MIRROR = {}


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    @api.model
    def _sf_session_key(self):
        if request and getattr(request, "session", None) and getattr(request.session, "sid", None):
            return (self.env.cr.dbname, request.session.sid)
        return None

    @api.model
    def _sf_session_store(self):
        """Return HTTP session dict, or a cursor-scoped fallback dict in unit tests."""
        if request:
            return request.session
        store = getattr(self.env.cr, "_sf_kiosk_session", None)
        if store is None:
            store = {}
            self.env.cr._sf_kiosk_session = store
        return store

    @api.model
    def _get_sf_connected_ids(self):
        store = self._sf_session_store()
        key = self._sf_session_key()
        raw = store.get("employees_connected")
        if key:
            with _SF_SESSION_LOCK:
                mirrored = _SF_SESSION_MIRROR.get(key)
                if mirrored and "employees_connected" in mirrored:
                    raw = mirrored["employees_connected"]
                    if store.get("employees_connected") != raw:
                        store["employees_connected"] = list(raw)
        return [int(x) for x in (raw or []) if x]

    @api.model
    def _set_sf_connected_ids(self, emp_ids):
        store = self._sf_session_store()
        seen = []
        for eid in emp_ids:
            iv = int(eid)
            if iv and iv not in seen:
                seen.append(iv)
        store["employees_connected"] = seen
        key = self._sf_session_key()
        if key:
            with _SF_SESSION_LOCK:
                _SF_SESSION_MIRROR.setdefault(key, {})["employees_connected"] = list(seen)

    @api.model
    def _get_sf_session_owner_id(self):
        store = self._sf_session_store()
        key = self._sf_session_key()
        owner = store.get("session_owner")
        if key:
            with _SF_SESSION_LOCK:
                mirrored = _SF_SESSION_MIRROR.get(key)
                if mirrored and "session_owner" in mirrored:
                    owner = mirrored["session_owner"]
                    if store.get("session_owner") != owner:
                        store["session_owner"] = owner
        return int(owner) if owner else False

    @api.model
    def _set_sf_session_owner_id(self, emp_id):
        store = self._sf_session_store()
        val = int(emp_id) if emp_id else False
        store["session_owner"] = val
        key = self._sf_session_key()
        if key:
            with _SF_SESSION_LOCK:
                _SF_SESSION_MIRROR.setdefault(key, {})["session_owner"] = val

    def _serialize_sf_employee(self, active_wc_map=None, last_active_map=None):
        self.ensure_one()
        active_wc_map = active_wc_map or {}
        last_active_map = last_active_map or {}
        has_pin = bool(self.sudo().pin)
        return {
            "id": self.id,
            "name": self.name,
            "has_pin": has_pin,
            "workcenters": active_wc_map.get(self.id, []),
            "last_active": last_active_map.get(self.id, False),
        }

    def pin_validation(self, pin=False):
        self.ensure_one()
        stored_pin = (self.sudo().pin or "").strip()
        if not stored_pin:
            return True
        return str(pin or "").strip() == stored_pin

    def login(self, pin=False, set_in_session=True):
        self.ensure_one()
        if not self.pin_validation(pin=pin):
            return False
        connected = self._get_sf_connected_ids()
        if self.id not in connected:
            connected.append(self.id)
            self._set_sf_connected_ids(connected)
        if set_in_session:
            self._set_sf_session_owner_id(self.id)
        return True

    def logout(self, pin=False, unchecked=False):
        for emp in self:
            if not unchecked and not emp.pin_validation(pin=pin):
                return False
        self.stop_all_workorder_from_employee()
        connected = [eid for eid in self._get_sf_connected_ids() if eid not in self.ids]
        self._set_sf_connected_ids(connected)
        if self._get_sf_session_owner_id() in self.ids:
            self._set_sf_session_owner_id(False)
        return True

    @api.model
    def remove_session_owner(self):
        self._set_sf_session_owner_id(False)
        return True

    def stop_all_workorder_from_employee(self):
        if not self:
            return True
        emp_ids = self.ids
        open_logs = (
            self.env["mrp.workcenter.productivity"]
            .sudo()
            .search(
                [
                    ("employee_id", "in", emp_ids),
                    ("date_end", "=", False),
                ]
            )
        )
        affected_wos = open_logs.mapped("workorder_id")
        if open_logs:
            open_logs._close()
        extra_wos = (
            self.env["mrp.workorder"]
            .sudo()
            .search(
                [
                    ("employee_ids", "in", emp_ids),
                ]
            )
        )
        for wo in affected_wos | extra_wos:
            wo.write({"employee_ids": [Command.unlink(eid) for eid in emp_ids]})
        return True

    def set_employees_connected(self):
        """Replace connected operators from Select Operators; stop timers on removed ones."""
        current_ids = set(self._get_sf_connected_ids())
        new_ids = list(self.ids)
        removed_ids = list(current_ids - set(new_ids))
        if removed_ids:
            self.sudo().browse(removed_ids).exists().stop_all_workorder_from_employee()
        self._set_sf_connected_ids(new_ids)
        owner = self._get_sf_session_owner_id()
        if owner and owner not in new_ids:
            self._set_sf_session_owner_id(False)
        elif not owner and len(new_ids) == 1:
            candidate = self.sudo().browse(new_ids[0]).exists()
            if candidate and not candidate.pin:
                self._set_sf_session_owner_id(candidate.id)
        return True

    @api.model
    def get_all_employees(self, login=False):
        """Return Shop Floor operator roster, connected operators, and active session owner."""
        company_ids = self.env.companies.ids
        all_emps = self.sudo().search(
            [("company_id", "in", company_ids + [False])],
            order="name asc, id asc",
        )
        valid_ids = set(all_emps.ids)
        connected_ids = [eid for eid in self._get_sf_connected_ids() if eid in valid_ids]
        owner_id = self._get_sf_session_owner_id()
        if owner_id and owner_id not in valid_ids:
            owner_id = False
            self._set_sf_session_owner_id(False)

        if login and not owner_id:
            user_emp = self.env.user.employee_id.sudo()
            if user_emp and user_emp.id in valid_ids:
                if user_emp.id not in connected_ids:
                    connected_ids.append(user_emp.id)
                if not user_emp.pin:
                    owner_id = user_emp.id
                    self._set_sf_session_owner_id(owner_id)
            self._set_sf_connected_ids(connected_ids)
        else:
            self._set_sf_connected_ids(connected_ids)

        if owner_id and owner_id not in connected_ids:
            connected_ids.append(owner_id)
            self._set_sf_connected_ids(connected_ids)

        # Build active workcenters and last_active per connected employee
        active_wc_map = defaultdict(list)
        last_active_map = {}
        if connected_ids:
            now = fields.Datetime.now()
            Productivity = self.env["mrp.workcenter.productivity"].sudo()
            open_logs = Productivity.search(
                [
                    ("employee_id", "in", connected_ids),
                    ("date_end", "=", False),
                    ("workorder_id", "!=", False),
                ]
            )
            # Group open logs by (emp_id, wc_id)
            open_by_emp_wc = defaultdict(list)
            for log in open_logs:
                open_by_emp_wc[(log.employee_id.id, log.workcenter_id.id)].append(log)

            for (emp_id, _wc_id), logs in open_by_emp_wc.items():
                wc = logs[0].workcenter_id
                wo_ids = list({lg.workorder_id.id for lg in logs})
                # Include closed logs on those same active workorders for this employee
                closed_logs = Productivity.search(
                    [
                        ("employee_id", "=", emp_id),
                        ("workorder_id", "in", wo_ids),
                        ("date_end", "!=", False),
                    ]
                )
                total_min = sum(cl.duration or 0.0 for cl in closed_logs)
                earliest_open = None
                for lg in logs:
                    if lg.date_start:
                        delta_min = max(0.0, (now - lg.date_start).total_seconds() / 60.0)
                        total_min += delta_min
                        if not earliest_open or lg.date_start < earliest_open:
                            earliest_open = lg.date_start
                active_wc_map[emp_id].append(
                    {
                        "id": wc.id,
                        "name": wc.name,
                        "color": ((wc.id - 1) % 11) + 1,
                        "duration": round(total_min, 4),
                        "open_count": len(logs),
                        "ongoing": True,
                    }
                )

            # Last seen timestamp for inactive connected employees
            recent_logs = Productivity.search(
                [("employee_id", "in", connected_ids), ("date_end", "!=", False)],
                order="date_end desc",
            )
            for log in recent_logs:
                if log.employee_id.id not in last_active_map and log.date_end:
                    last_active_map[log.employee_id.id] = fields.Datetime.to_string(log.date_end)

        connected_recs = self.sudo().browse(connected_ids)
        connected_list = [
            emp._serialize_sf_employee(active_wc_map, last_active_map) for emp in connected_recs
        ]
        admin_data = False
        if owner_id:
            owner_rec = self.sudo().browse(owner_id)
            if owner_rec.exists():
                admin_data = owner_rec._serialize_sf_employee(active_wc_map, last_active_map)

        return {
            "admin": admin_data,
            "connected": connected_list,
            "all": [emp._serialize_sf_employee() for emp in all_emps],
            "is_hr_officer": self.env.user.has_group("hr.group_hr_user"),
        }
