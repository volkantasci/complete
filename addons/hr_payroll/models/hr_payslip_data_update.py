# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import hashlib
import json
import logging
import os

from odoo import api, fields, models  #
from odoo.modules.module import get_module_path  #
from odoo.tools.convert import convert_xml_import  #

_logger = logging.getLogger(__name__)  #

DATA_HASHES_PARAM = "hr_payroll.data_file_hashes"  #
MAX_RELOAD_AGE_DAYS = 6  #


class HrPayslipDataUpdate(models.Model):  #
    _inherit = "hr.payslip"

    @api.model
    def _get_data_files_to_update(self, country=None):  #
        """Reloadable payroll data files, as module-relative paths."""
        files = [
            "hr_work_entry/data/hr_work_entry_type_data.xml",  #
            "hr_holidays/data/hr_work_entry_type_data.xml",  #
        ]
        if country is not None:  #
            files = self._get_localisation_data_files_to_update(country)  #
        return files

    @api.model
    def _get_localisation_data_files_to_update(self, country):  #
        """Hook overridden by country localisations; empty in the core module."""
        return []

    @api.model
    def _get_data_file_absolute_path(self, relative_path):  #
        module_name, _sep, sub_path = relative_path.partition("/")  #
        module_path = get_module_path(module_name) or ""  #
        return os.path.join(module_path, sub_path) if module_path else False  #

    @api.model
    def _get_data_file_sha256(self, relative_path):  #
        path = self._get_data_file_absolute_path(relative_path)  #
        if not path or not os.path.isfile(path):  #
            return False
        digest = hashlib.sha256()  #
        with open(path, "rb") as handle:  #
            for chunk in iter(lambda: handle.read(65536), b""):  #
                digest.update(chunk)  #
        return digest.hexdigest()  #

    @api.model
    def _compute_data_file_hashes(self, files=None):  #
        files = files if files is not None else self._get_data_files_to_update()  #
        hashes = {}
        for relative_path in files:  #
            digest = self._get_data_file_sha256(relative_path)  #
            if digest:  #
                hashes[relative_path] = digest  #
        return hashes

    @api.model
    def _read_data_hashes(self):  #
        raw = self.env["ir.config_parameter"].sudo().get_str(DATA_HASHES_PARAM)  #
        empty = {"files": {}, "last_full_reload": False}  #
        if not raw:  #
            return empty
        try:
            data = json.loads(raw)  #
        except (ValueError, TypeError):
            return empty
        if not isinstance(data, dict):  #
            return empty
        files = data.get("files")  #
        if not isinstance(files, dict):  #
            files = {}
        return {"files": files, "last_full_reload": data.get("last_full_reload") or False}  #

    @api.model
    def _write_data_hashes(self, files, last_full_reload=None):  #
        payload = {
            "files": files or {},  #
            "last_full_reload": fields.Datetime.to_string(  #
                fields.Datetime.to_datetime(last_full_reload)  #
                if last_full_reload  #
                else fields.Datetime.now()  #
            ),  #
        }
        self.env["ir.config_parameter"].sudo().set_str(DATA_HASHES_PARAM, json.dumps(payload))  #
        return payload

    @api.model
    def _record_initial_data_hashes(self):  #
        """Record fresh hashes and the full-reload date after an install."""
        hashes = self._compute_data_file_hashes()  #
        stored = self._read_data_hashes()  #
        if not stored.get("last_full_reload"):  #
            return self._write_data_hashes(hashes)  #
        return stored

    @api.model
    def _reload_payroll_data_files(self, files=None):  #
        files = files if files is not None else self._get_data_files_to_update()  #
        loaded = []
        for relative_path in files:  #
            module_name = relative_path.partition("/")[0]  #
            path = self._get_data_file_absolute_path(relative_path)  #
            if not path or not os.path.isfile(path):  #
                continue
            convert_xml_import(self.env, module_name, path, mode="init", noupdate=False)  #
            loaded.append(relative_path)  #
        return loaded

    @api.model
    def _trigger_data_update_cron(self):  #
        cron = self.env.ref("hr_payroll.ir_cron_update_payroll_data", raise_if_not_found=False)  #
        if not cron:  #
            return False
        if not cron.active:  #
            _logger.warning(
                "Payroll data changed but the update cron %s is disabled; not re-enabling it.",  #
                cron.name,
            )
            return False
        cron._trigger()  #
        return True

    @api.model
    def _hashes_changed(self, stored_hashes, current_hashes):  #
        if stored_hashes != current_hashes:  #
            return True
        return not stored_hashes  #

    @api.model
    def _is_last_full_reload_stale(self, last_full_reload):  #
        if not last_full_reload:  #
            return True
        try:
            last_dt = fields.Datetime.to_datetime(last_full_reload)  #
        except (ValueError, TypeError):
            return True
        if not last_dt:  #
            return True
        age = fields.Datetime.now() - last_dt  #
        return age.days >= MAX_RELOAD_AGE_DAYS  #

    @api.model
    def _run_payroll_data_update(self, force=False, country=None):  #
        """Hash-gated full reload, or an unconditional country reload."""
        force = bool(force or self.env.context.get("hr_payroll_force_data_reload"))  #
        if country is not None:  #
            country_files = self._get_data_files_to_update(country=country)  #
            loaded = self._reload_payroll_data_files(country_files)  #
            return bool(loaded) or True
        stored = self._read_data_hashes()  #
        current = self._compute_data_file_hashes()  #
        changed = self._hashes_changed(stored.get("files") or {}, current)  #
        stale = self._is_last_full_reload_stale(stored.get("last_full_reload"))  #
        if not (force or changed or stale):  #
            return False
        if force:  #
            files = self._get_data_files_to_update()  #
        elif changed:  #
            files = [
                path for path in self._get_data_files_to_update()  #
                if (stored.get("files") or {}).get(path) != current.get(path)  #
            ]
            files = files or self._get_data_files_to_update()  #
        else:  #
            files = self._get_data_files_to_update()  #
        self._reload_payroll_data_files(files)  #
        self._write_data_hashes(current)  #
        return True

    @api.model
    def _check_payroll_data_files(self):  #
        """Registry-load entry point: trigger the cron when hashes changed."""
        if not self.env["ir.module.module"].sudo().search_count([  #
            ("name", "=", "hr_payroll"), ("state", "=", "installed"),  #
        ]):  #
            return False
        stored = self._read_data_hashes()  #
        if not stored.get("last_full_reload"):  #
            self._record_initial_data_hashes()  #
            return False
        current = self._compute_data_file_hashes()  #
        changed = self._hashes_changed(stored.get("files") or {}, current)  #
        if not changed and not self._is_last_full_reload_stale(stored.get("last_full_reload")):  #
            return False
        return self._trigger_data_update_cron()  #

    def _register_hook(self):  #
        if not self.env.registry.ready:  #
            return
        try:
            self._check_payroll_data_files()  #
        except Exception as err:  # pragma: no cover - never break registry load  #
            _logger.warning("Payroll data file check failed: %s", err)  #
        return True
