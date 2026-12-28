# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, time
from urllib.parse import urlsplit

from odoo import api, fields, models
from odoo.exceptions import AccessError


class AccountAnalyticLineAssistant(models.Model):
    _inherit = "account.analytic.line"

    # ------------------------------------------------------------------
    # R14 server support: rules, Odoo pages, assistant events, targets
    # ------------------------------------------------------------------

    @api.model
    def _get_assistant_odoo_models(self):
        """Return the target models the assistant resolves and exposes."""
        return ["project.project", "project.task"]

    @api.model
    def _get_assistant_events_getters(self):
        """Return callables producing assistant events for a date interval."""
        return [self._get_assistant_calendar_events]

    @api.model
    def get_assistant_rules(self):
        """Return the assistant rules visible to the current user."""
        rules = self.env["aw.rule"].search([])
        fields_list = [
            "id",
            "name",
            "sequence",
            "template",
            "description",
            "regex",
            "project_id",
            "task_id",
            "always_active",
            "side_activity",
            "threshold",
            "type",
        ]
        return rules.read(fields_list)

    @api.model
    def get_assistant_models_data(self):
        """Return the target models the assistant resolves with their target fields."""
        result = {}
        for model_name in self._get_assistant_odoo_models():
            if model_name not in self.env:
                continue
            model = self.env[model_name]
            result[model_name] = {
                "target_fields": [
                    fname for fname in ("project_id", "task_id") if fname in model._fields
                ],
                "name_field": model._rec_name or "name",
            }
        return result

    @api.model
    def _assistant_day_bounds(self, date_from, date_to=None):
        """Return UTC datetime bounds for ISO date strings."""
        start = datetime.combine(fields.Date.to_date(date_from), time.min)
        end = datetime.combine(fields.Date.to_date(date_to or date_from), time.max)
        return start, end

    @api.model
    def _format_assistant_event(self, event):
        """Normalize one assistant event payload."""
        target = self._assistant_clean_target(event)
        start = event.get("start")
        stop = event.get("stop")
        duration = event.get("duration")
        if duration is None and start and stop:
            start_dt = fields.Datetime.to_datetime(start)
            stop_dt = fields.Datetime.to_datetime(stop)
            duration = max(0, int((stop_dt - start_dt).total_seconds()))
        return {
            "id": event.get("id"),
            "name": event.get("name") or "",
            "start": fields.Datetime.to_string(start) if isinstance(start, datetime) else start,
            "stop": fields.Datetime.to_string(stop) if isinstance(stop, datetime) else stop,
            "duration": int(duration or 0),
            "project_id": target["project_id"],
            "task_id": target["task_id"],
            "model": target.get("model") or False,
            "source_id": target.get("source_id") or False,
            "source_name": event.get("source_name") or False,
            "is_odoo_event": True,
            "always_active": False,
        }

    @api.model
    def _get_assistant_calendar_events(self, date_from, date_to=None):
        """Return the current user's calendar meetings overlapping the day."""
        if "calendar.event" not in self.env:
            return []
        start, end = self._assistant_day_bounds(date_from, date_to)
        user = self.env.user
        domain = [
            ("start", "<=", fields.Datetime.to_string(end)),
            ("stop", ">=", fields.Datetime.to_string(start)),
            "|",
            ("user_id", "=", user.id),
            ("partner_ids", "in", [user.partner_id.id]),
        ]
        try:
            events = self.env["calendar.event"].search(domain, order="start, id")
        except AccessError:
            return []
        if not events:
            return []
        read_fields = ["id", "name", "start", "stop", "duration"]
        for fname in ("project_id", "task_id"):
            if fname in events._fields:
                read_fields.append(fname)
        result = []
        for event in events:
            data = event.read(read_fields)[0]
            raw = {
                "id": data["id"],
                "name": data["name"],
                "start": data["start"],
                "stop": data["stop"],
                "project_id": data.get("project_id") or False,
                "task_id": data.get("task_id") or False,
                "source_name": data.get("name"),
            }
            result.append(self._format_assistant_event(raw))
        return result

    @api.model
    def get_assistant_events(self, date_from, date_to=None):
        """Collect assistant events (calendar meetings, extension getters)."""
        events = []
        for getter in self._get_assistant_events_getters():
            if isinstance(getter, str):
                getter = getattr(self, getter)
            try:
                produced = getter(date_from, date_to) or []
            except AccessError:
                continue
            for event in produced:
                events.append(self._format_assistant_event(event))
        return events

    # ------------------------------------------------------------------
    # Target normalisation and resolution
    # ------------------------------------------------------------------

    @api.model
    def _assistant_record_pair(self, record):
        """Return [id, display_name] for a readable record, else False."""
        if not record:
            return False
        try:
            record.check_access("read")
            return [record.id, record.display_name]
        except AccessError:
            return False

    @api.model
    def _assistant_clean_target(self, target):
        """Normalise a project/task target pair; equivalent targets share a shape."""
        target = target or {}
        project = target.get("project_id")
        task = target.get("task_id")
        if isinstance(project, (list, tuple)):
            project = project[0] if project else False
        if isinstance(task, (list, tuple)):
            task = task[0] if task else False
        return {
            "project_id": project or False,
            "task_id": task or False,
            "model": target.get("model") or False,
            "source_id": target.get("source_id") or False,
        }

    @api.model
    def _assistant_target_for_record(self, record):
        """Build the target entry payload for one resolved record."""
        if record._name == "project.project":
            return {
                "model": record._name,
                "source_id": record.id,
                "source_name": record.display_name,
                "project_id": [record.id, record.display_name],
                "task_id": False,
            }
        if record._name == "project.task":
            project = self._assistant_read_relation(record, "project_id")
            return {
                "model": record._name,
                "source_id": record.id,
                "source_name": record.display_name,
                "project_id": project,
                "task_id": [record.id, record.display_name],
            }
        project = self._assistant_read_relation(record, "project_id")
        task = self._assistant_read_relation(record, "task_id")
        return {
            "model": record._name,
            "source_id": record.id,
            "source_name": record.display_name,
            "project_id": project,
            "task_id": task,
        }

    @api.model
    def _assistant_read_relation(self, record, fname):
        """Read a many2one relation with the user's access; absent when unreadable."""
        if fname not in record._fields:
            return False
        raw_id = record[fname].id if record[fname] else False
        comodel = record._fields[fname].comodel_name
        if not raw_id or comodel not in self.env:
            return False
        try:
            related = self.env[comodel].search([("id", "=", raw_id)], limit=1)
        except AccessError:
            return False
        return self._assistant_record_pair(related)

    @api.model
    def resolve_assistant_models_targets(self, models_data):
        """Resolve requested target records with user rights and selected companies."""
        result = {}
        if not models_data:
            return result
        company_ids = list(self.env.companies.ids) + [False]
        for model_name, raw_ids in models_data.items():
            if model_name not in self.env:
                continue
            model = self.env[model_name]
            ids = []
            for rid in raw_ids or []:
                try:
                    ids.append(int(rid))
                except (TypeError, ValueError):
                    continue
            if not ids:
                result[model_name] = {}
                continue
            domain = [("id", "in", ids)]
            if "company_id" in model._fields:
                domain.append(("company_id", "in", company_ids))
            try:
                records = model.search(domain)
            except AccessError:
                result[model_name] = {}
                continue
            entries = {}
            for record in records:
                try:
                    entry = self._assistant_target_for_record(record)
                except AccessError:
                    continue
                entries[record.id] = entry
            result[model_name] = entries
        return result

    # ------------------------------------------------------------------
    # Odoo page resolution for browser activities (R14.2)
    # ------------------------------------------------------------------

    @api.model
    def resolve_assistant_odoo_page(self, url):
        """Resolve one Odoo page address to its application and record."""
        if not url:
            return False
        split = urlsplit(str(url))
        segments = [seg for seg in split.path.split("/") if seg]
        if not segments or segments[0] not in ("odoo", "web", "my"):
            return False
        rest = segments[1:]
        empty = {
            "application": False,
            "record": False,
            "project_id": False,
            "task_id": False,
            "url": url,
        }
        if not rest:
            return empty
        slug = rest[0]
        Action = self.env["ir.actions.act_window"].sudo()
        try:
            action = Action.search([("path", "=", slug)], limit=1)
        except (AccessError, ValueError):
            action = Action.browse()
        if not action and slug.startswith("action-") and slug[7:].isdigit():
            action = Action.browse(int(slug[7:])).exists()
        menu = False
        if action:
            try:
                menu = (
                    self.env["ir.ui.menu"]
                    .sudo()
                    .search([("action", "=", f"ir.actions.act_window,{action.id}")], limit=1)
                )
            except AccessError:
                menu = False
        application = False
        if menu:
            root = menu
            seen = set()
            while root.parent_id and root.id not in seen:
                seen.add(root.id)
                root = root.parent_id
            application = root.name
        elif action:
            application = action.name
        action_model = action.res_model if action else False
        record = False
        project_id = False
        task_id = False
        if len(rest) >= 2 and rest[1].isdigit() and action_model and action_model in self.env:
            try:
                rec = self.env[action_model].search([("id", "=", int(rest[1]))], limit=1)
            except AccessError:
                rec = False
            if rec:
                pair = self._assistant_record_pair(rec)
                if pair:
                    record = {"model": action_model, "id": rec.id, "display_name": pair[1]}
                    try:
                        target = self._assistant_target_for_record(rec)
                        project_id = target["project_id"]
                        task_id = target["task_id"]
                    except AccessError:
                        project_id = False
                        task_id = False
        return {
            "application": application,
            "record": record,
            "project_id": project_id,
            "task_id": task_id,
            "url": url,
        }

    @api.model
    def resolve_assistant_odoo_pages(self, urls):
        """Resolve a batch of Odoo page addresses."""
        return {url: self.resolve_assistant_odoo_page(url) for url in (urls or [])}
