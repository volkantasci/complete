# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime

from odoo import Command, _, api, fields, models
from odoo.tools import SQL

from .data_cleaning_rule import apply_cleaning_rules
from .data_merge_model import _delta_for_period, _system_users_domain

AUTO_CLEAN_BATCH = 5000
MANUAL_CREATE_BATCH = 50000


def _compose_sql_expr(base_expr, rules):
    expr = base_expr
    has_html = False
    for rule in rules.sorted("sequence"):
        code = rule.action_technical
        if code == "trim_all":
            expr = SQL(r"regexp_replace(%s, '\s+', '', 'g')", expr)
        elif code == "trim_superfluous":
            expr = SQL(r"btrim(regexp_replace(%s, '\s+', ' ', 'g'))", expr)
        elif code == "case_first":
            expr = SQL("initcap(%s)", expr)
        elif code == "case_upper":
            expr = SQL("upper(%s)", expr)
        elif code == "case_lower":
            expr = SQL("lower(%s)", expr)
        elif code == "html":
            has_html = True
        elif code == "phone":
            return None, False
    return expr, has_html


def _resolve_record_country(env, record):
    if "country_id" in record._fields and record.country_id:
        return record.country_id
    if "company_id" in record._fields and record.company_id.country_id:
        return record.company_id.country_id
    return env.company.country_id


class DcModel(models.Model):
    _name = "data_cleaning.model"
    _description = "Field Cleaning Model"
    _order = "name"

    active = fields.Boolean(string="Active", default=True)
    name = fields.Char(
        string="Name",
        required=True,
        compute="_compute_name",
        store=True,
        readonly=False,
    )
    res_model_id = fields.Many2one(
        comodel_name="ir.model",
        string="Model",
        required=True,
        ondelete="cascade",
        domain=[("transient", "=", False), ("abstract", "=", False)],
    )
    res_model_name = fields.Char(
        string="Model Name",
        related="res_model_id.model",
        store=True,
        readonly=True,
    )
    cleaning_mode = fields.Selection(
        selection=[("manual", "Manual"), ("automatic", "Automatic")],
        string="Cleaning Mode",
        required=True,
        default="manual",
    )
    rule_ids = fields.One2many(
        comodel_name="data_cleaning.rule",
        inverse_name="cleaning_model_id",
        string="Rules",
    )
    records_to_clean_count = fields.Integer(
        string="Records Count",
        compute="_compute_records_to_clean_count",
    )
    notify_user_ids = fields.Many2many(
        comodel_name="res.users",
        string="Notify Users",
        default=lambda self: self.env.user,
        domain=lambda self: _system_users_domain(self.env),
    )
    notify_frequency = fields.Integer(string="Notify Every", default=1)
    notify_frequency_period = fields.Selection(
        selection=[("days", "Days"), ("weeks", "Weeks"), ("months", "Months")],
        string="Notify Period",
        default="weeks",
    )
    last_notification = fields.Datetime(string="Last Notification", readonly=True)

    _check_notif_freq = models.Constraint(
        "CHECK(notify_frequency > 0)",
        "Notification frequency must be strictly greater than zero.",
    )

    @api.depends("res_model_id")
    def _compute_name(self):
        for cfg in self:
            if not cfg.name and cfg.res_model_id:
                cfg.name = cfg.res_model_id.name

    def _compute_records_to_clean_count(self):
        grouped = dict(
            self.env["data_cleaning.record"]._read_group(
                domain=[("cleaning_model_id", "in", self.ids), ("active", "=", True)],
                groupby=["cleaning_model_id"],
                aggregates=["__count"],
            )
        )
        for cfg in self:
            cfg.records_to_clean_count = grouped.get(cfg, 0)

    @api.onchange("res_model_id")
    def _onchange_res_model_id(self):
        stale = self.rule_ids.filtered(lambda r: r.field_id.model_id != self.res_model_id)
        if stale:
            self.rule_ids = [Command.unlink(r.id) for r in stale]
        if self.res_model_id:
            self.name = self.res_model_id.name

    @api.onchange("cleaning_mode")
    def _onchange_cleaning_mode(self):
        if self.cleaning_mode == "automatic":
            return {
                "warning": {
                    "title": _("Automatic Cleaning Advisory"),
                    "message": _(
                        "Automatic field cleaning updates records on schedule without manual "
                        "review, and modified field values cannot be reverted automatically."
                    ),
                }
            }
        return None

    def write(self, vals):
        if vals.get("active") is False:
            self.env["data_cleaning.record"].with_context(active_test=False).search(
                [("cleaning_model_id", "in", self.ids)]
            ).unlink()
        return super().write(vals)

    def _clean_records_format_phone(self, target, fname, rules):
        candidates = target.sudo().search([(fname, "not in", (False, ""))])
        dirty = {}
        for rec in candidates:
            raw = rec[fname] or ""
            country = _resolve_record_country(self.env, rec)
            cleaned = apply_cleaning_rules(raw, rules, country=country)
            if cleaned != raw:
                dirty[rec.id] = cleaned
        return dirty

    def _find_dirty_values(self, target, field_rec, rules):
        fname = field_rec.name
        field = target._fields.get(fname)
        if not field or not field.store:
            return {}
        if any(r.action == "phone" for r in rules):
            return self._clean_records_format_phone(target, fname, rules)

        query = target.sudo()._search([])
        raw_sql = SQL("(%s)::text", target._field_to_sql(target._table, fname, query))
        transformed_sql, has_html = _compose_sql_expr(raw_sql, rules)
        diff_clauses = [SQL("%s <> %s", raw_sql, transformed_sql)]
        if has_html:
            diff_clauses.append(SQL("%s ~ '<[a-zA-Z!/][^>]*>'", raw_sql))
        where_sql = query.where_clause or SQL("TRUE")
        stmt = SQL(
            """
            SELECT %(base)s.id
            FROM %(from_clause)s
            WHERE (%(where_sql)s)
              AND %(raw_sql)s IS NOT NULL
              AND char_length(%(raw_sql)s) > 0
              AND (%(diff_sql)s)
            """,
            base=SQL.identifier(target._table),
            from_clause=query.from_clause,
            where_sql=where_sql,
            raw_sql=raw_sql,
            diff_sql=SQL(" OR ").join(diff_clauses),
        )
        self.env.cr.execute(stmt)
        cand_ids = [row[0] for row in self.env.cr.fetchall()]
        dirty = {}
        for rec in target.sudo().browse(cand_ids):
            raw = rec[fname] or ""
            cleaned = apply_cleaning_rules(raw, rules)
            if cleaned != raw:
                dirty[rec.id] = cleaned
        return dirty

    def _clean_records(self, batch_commits=False):
        rec_model = self.env["data_cleaning.record"].with_context(active_test=False)
        for cfg in self:
            if cfg.res_model_name not in self.env:
                continue
            target = self.env[cfg.res_model_name]
            by_field = {}
            for rule in cfg.rule_ids.sorted("sequence"):
                by_field.setdefault(rule.field_id, self.env["data_cleaning.rule"])
                by_field[rule.field_id] |= rule

            stale_fields = rec_model.search(
                [
                    ("cleaning_model_id", "=", cfg.id),
                    ("field_id", "not in", [f.id for f in by_field]),
                ]
            )
            stale_fields.unlink()

            for field_rec, rules in by_field.items():
                dirty_map = cfg._find_dirty_values(target, field_rec, rules)
                existing = rec_model.search(
                    [("cleaning_model_id", "=", cfg.id), ("field_id", "=", field_rec.id)]
                )
                if cfg.cleaning_mode == "automatic":
                    existing.filtered("active").unlink()
                    items = list(dirty_map.items())
                    for idx in range(0, len(items), AUTO_CLEAN_BATCH):
                        for rid, new_val in items[idx : idx + AUTO_CLEAN_BATCH]:
                            target.sudo().browse(rid).write({field_rec.name: new_val})
                        if batch_commits:
                            self.env.cr.commit()
                    continue

                by_res_id = {row.res_id: row for row in existing}
                obsolete = existing.filtered(
                    lambda r, dirty=dirty_map: r.active and r.res_id not in dirty
                )
                if obsolete:
                    obsolete.unlink()
                rule_ids_cmd = [Command.set(rules.ids)]
                to_create = []
                for rid in dirty_map:
                    current_row = by_res_id.get(rid)
                    if current_row:
                        if current_row.active and set(current_row.rule_ids.ids) != set(rules.ids):
                            current_row.write({"rule_ids": rule_ids_cmd})
                    else:
                        to_create.append(
                            {
                                "cleaning_model_id": cfg.id,
                                "field_id": field_rec.id,
                                "res_id": rid,
                                "rule_ids": rule_ids_cmd,
                            }
                        )
                for idx in range(0, len(to_create), MANUAL_CREATE_BATCH):
                    rec_model.create(to_create[idx : idx + MANUAL_CREATE_BATCH])
                    if batch_commits:
                        self.env.cr.commit()
        return True

    def open_records(self):
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id(
            "data_cleaning.action_data_cleaning_record"
        )
        action["context"] = {"searchpanel_default_cleaning_model_id": self.id}
        return action

    def action_clean_records(self):
        self.ensure_one()
        self._clean_records()
        return self.open_records()

    def refresh_clean_records(self):
        self.search([("active", "=", True)])._clean_records(batch_commits=False)
        action = self.env["ir.actions.actions"]._for_xml_id(
            "data_cleaning.action_data_cleaning_record"
        )
        selected = self.env.context.get("cleaning_model_id")
        if selected:
            action["context"] = {"searchpanel_default_cleaning_model_id": selected}
        return action

    @api.model
    def _notify_records_to_clean(self):
        now = fields.Datetime.now()
        menu = self.env.ref("data_recycle.menu_data_cleaning_root", raise_if_not_found=False)
        menu_id = menu.id if menu else 0
        qweb = self.env["ir.qweb"]
        rec_model = self.env["data_cleaning.record"]
        manuals = self.search(
            [
                ("active", "=", True),
                ("cleaning_mode", "=", "manual"),
                ("notify_user_ids", "!=", False),
            ]
        )
        for cfg in manuals:
            delta = _delta_for_period(cfg.notify_frequency or 1, cfg.notify_frequency_period)
            last_sent = cfg.last_notification or datetime(1970, 1, 1)
            if last_sent + delta > now:
                continue
            count = rec_model.search_count(
                [
                    ("cleaning_model_id", "=", cfg.id),
                    ("active", "=", True),
                    ("create_date", ">=", now - delta),
                ]
            )
            if not count:
                continue
            body = qweb._render(
                "data_cleaning.notification",
                {
                    "records_count": count,
                    "res_model_label": cfg.name,
                    "cleaning_model_id": cfg.id,
                    "menu_id": menu_id,
                },
            )
            self.env["mail.thread"].sudo().message_notify(
                partner_ids=cfg.notify_user_ids.mapped("partner_id").ids,
                subject=_("New field cleaning updates for %s", cfg.name),
                body=body,
                model=self._name,
                res_id=cfg.id,
            )
            cfg.last_notification = now

    @api.model
    def _cron_clean_records(self):
        self.search([("active", "=", True)])._clean_records(batch_commits=False)
        self._notify_records_to_clean()
