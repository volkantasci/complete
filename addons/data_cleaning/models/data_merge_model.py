# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import logging
from datetime import datetime

from dateutil.relativedelta import relativedelta
from odoo import Command, _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import SQL, str2bool
from odoo.tools.safe_eval import safe_eval

_logger = logging.getLogger(__name__)
AUTO_MERGE_CHUNK = 1000
STORED_MODEL_DOMAIN = [("abstract", "=", False), ("transient", "=", False)]
REMOVAL_CHOICES = [("archive", "Archive"), ("delete", "Delete")]
MODE_CHOICES = [("manual", "Manual"), ("automatic", "Automatic")]
PERIOD_CHOICES = [("days", "Days"), ("weeks", "Weeks"), ("months", "Months")]
ACTIVE_MERGE_ACTION_XMLID = "data_cleaning.action_data_merge_record"


def _load_panel_action(env, xmlid, ctx_key, ctx_val):
    action = env["ir.actions.actions"]._for_xml_id(xmlid)
    if ctx_val:
        action["context"] = {ctx_key: ctx_val}
    return action


def _read_bool_param(env, key, default=True):
    row = env["ir.config_parameter"].sudo().search([("key", "=", key)], limit=1)
    return str2bool(row.value, default=default) if row and row.value is not None else default


def _system_users_domain(env):
    group_id = env.ref("base.group_system").id
    rel_field = "all_group_ids" if "all_group_ids" in env["res.users"]._fields else "group_ids"
    return [(rel_field, "in", [group_id])]


def _consolidate_clusters(raw_groups, merge_overlapping=True):
    if not raw_groups:
        return []
    if not merge_overlapping:
        unique = {tuple(sorted(set(grp))) for grp in raw_groups if len(set(grp)) >= 2}
        return [list(item) for item in sorted(unique)]

    parent = {}

    def find(node):
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            if ra < rb:
                parent[rb] = ra
            else:
                parent[ra] = rb

    for grp in raw_groups:
        ids = list(dict.fromkeys(grp))
        if len(ids) < 2:
            continue
        first = ids[0]
        parent.setdefault(first, first)
        for item in ids[1:]:
            parent.setdefault(item, item)
            union(first, item)

    buckets = {}
    for node in parent:
        buckets.setdefault(find(node), []).append(node)
    return [sorted(members) for members in buckets.values() if len(members) >= 2]


def _delta_for_period(amount, unit):
    mapping = {
        "days": relativedelta(days=amount),
        "weeks": relativedelta(weeks=amount),
        "months": relativedelta(months=amount),
    }
    return mapping.get(unit, relativedelta(weeks=amount or 1))


class DmModel(models.Model):
    _name = "data_merge.model"
    _description = "Deduplication Model"
    _order = "name"

    name = fields.Char(
        "Name", compute="_compute_name", copy=False, readonly=False, required=True, store=True
    )
    active = fields.Boolean("Active", default=True)
    res_model_id = fields.Many2one(
        "ir.model", "Model", domain=STORED_MODEL_DOMAIN, ondelete="cascade", required=True
    )
    res_model_name = fields.Char(
        "Model Name", readonly=True, related="res_model_id.model", store=True
    )
    domain = fields.Char("Domain")
    removal_mode = fields.Selection(REMOVAL_CHOICES, "Duplicate Removal", default="archive")
    merge_mode = fields.Selection(MODE_CHOICES, "Merge Mode", default="manual")
    custom_merge_method = fields.Boolean(
        "Uses Custom Merge", compute="_compute_custom_merge_method"
    )
    rule_ids = fields.One2many("data_merge.rule", "model_id", "Deduplication Rules")
    records_to_merge_count = fields.Integer(
        "Duplicates Count", compute="_compute_records_to_merge_count"
    )
    mix_by_company = fields.Boolean("Cross-Company", default=False)
    notify_user_ids = fields.Many2many(
        "res.users",
        string="Notify Users",
        default=lambda rec: rec.env.user,
        domain=lambda rec: _system_users_domain(rec.env),
    )
    notify_frequency = fields.Integer("Notify Every", default=1)
    notify_frequency_period = fields.Selection(PERIOD_CHOICES, "Notify Period", default="weeks")
    last_notification = fields.Datetime("Last Notification", readonly=True)
    similarity_threshold = fields.Integer("Similarity Threshold", default=75)
    is_contextual_merge_action = fields.Boolean("Contextual Action Rule", default=False)

    _uniq_name = models.Constraint(
        "UNIQUE(name)",
        "Another deduplication rule already uses this name.",
    )
    _check_notif_freq = models.Constraint(
        "CHECK(notify_frequency > 0)",
        "Notification frequency must be a positive number.",
    )

    @api.depends("res_model_id")
    def _compute_name(self):
        for cfg in self:
            if not cfg.name and cfg.res_model_id:
                cfg.name = cfg.res_model_id.name

    @api.depends("res_model_name")
    def _compute_custom_merge_method(self):
        for cfg in self:
            target = self.env.get(cfg.res_model_name)
            cfg.custom_merge_method = bool(target is not None and hasattr(target, "_merge_method"))

    def _compute_records_to_merge_count(self):
        rec_model = self.env["data_merge.record"]
        hint_ids = self.env.context.get("data_merge_model_ids") or self.ids
        grouped = dict(
            rec_model._read_group(
                domain=[("model_id", "in", list(hint_ids)), ("active", "=", True)],
                groupby=["model_id"],
                aggregates=["__count"],
            )
        )
        for cfg in self:
            cfg.records_to_merge_count = grouped.get(cfg, 0)

    @api.constrains("res_model_id")
    def _check_prevent_merge(self):
        for cfg in self:
            target = self.env.get(cfg.res_model_name)
            if target is not None and getattr(target, "_prevent_merge", False):
                raise ValidationError(
                    _(
                        "Model '%s' forbids automated or rule-based deduplication.",
                        cfg.res_model_id.name,
                    )
                )

    @api.onchange("res_model_id")
    def _onchange_res_model_id(self):
        if self.res_model_name and self.res_model_name in self.env:
            self.env[self.res_model_name].check_access("read")
        stale = self.rule_ids.filtered(lambda r: r.field_id.model_id != self.res_model_id)
        if stale:
            self.rule_ids = [Command.unlink(r.id) for r in stale]
        if self.res_model_id:
            self.name = self.res_model_id.name

    @api.onchange("merge_mode")
    def _onchange_merge_mode(self):
        if self.merge_mode == "automatic":
            return {
                "warning": {
                    "title": _("Automatic Merge Advisory"),
                    "message": _(
                        "Scheduled automatic merges combine matching duplicate records without "
                        "manual confirmation, and merged records cannot be separated afterward."
                    ),
                }
            }
        return None

    def write(self, vals):
        if vals.get("active") is False:
            self.env["data_merge.group"].with_context(active_test=False).search(
                [("model_id", "in", self.ids)]
            ).unlink()
        res = super().write(vals)
        if "similarity_threshold" in vals:
            group_model = self.env["data_merge.group"].with_context(active_test=False)
            for cfg in self:
                cutoff = (cfg.similarity_threshold or 0) / 100.0
                obsolete = group_model.search(
                    [("model_id", "=", cfg.id), ("similarity", "<=", cutoff)]
                )
                obsolete.unlink()
        return res

    def unlink(self):
        self.env["mail.message"].sudo().search(
            [("model", "=", self._name), ("res_id", "in", self.ids)]
        ).unlink()
        return super().unlink()

    @api.model
    def _update_default_rules(self):
        if not self.env.registry.has_unaccent:
            return
        seeded = (
            self.env["data_merge.rule"]
            .sudo()
            .search(
                [
                    ("match_mode", "=", "exact"),
                    ("field_id.ttype", "in", ("char", "text", "many2one")),
                ]
            )
        )
        seeded.write({"match_mode": "accent"})

    def _query_rule_clusters(self, target, rule, base_domain, company_scoped):
        fname = rule.field_id.name
        field = target._fields.get(fname)
        if not field or not field.store:
            return []

        query = target.sudo()._search(base_domain)
        alias = target._table
        join_sql = SQL()
        if field.type == "many2one":
            comodel = self.env[field.comodel_name]
            rel_field = comodel._fields.get(comodel._rec_name)
            if rel_field and rel_field.store:
                try:
                    rel_alias = f"__dm_rel_{rule.id}"
                    rel_sql = comodel._field_to_sql(rel_alias, rel_field.name)
                except (
                    AccessError,
                    AttributeError,
                    KeyError,
                    TypeError,
                    ValueError,
                ):
                    rel_sql = None
            else:
                rel_sql = None
            if rel_sql is not None:
                join_sql = SQL(
                    "INNER JOIN %(rel_tbl)s AS %(rel_alias)s "
                    "ON %(rel_alias)s.id = %(base)s.%(col)s",
                    rel_tbl=SQL.identifier(comodel._table),
                    rel_alias=SQL.identifier(rel_alias),
                    base=SQL.identifier(alias),
                    col=SQL.identifier(fname),
                )
                val_sql = rel_sql
            else:
                val_sql = target._field_to_sql(alias, fname, query)
        else:
            val_sql = target._field_to_sql(alias, fname, query)

        text_sql = SQL("(%s)::text", val_sql)
        key_sql = SQL("unaccent(lower(%s))", text_sql) if rule.match_mode == "accent" else text_sql
        where_sql = query.where_clause or SQL("TRUE")
        group_cols = (
            SQL("%(key)s, %(base)s.company_id", key=key_sql, base=SQL.identifier(alias))
            if company_scoped
            else key_sql
        )
        stmt = SQL(
            """
            SELECT array_agg(%(base)s.id ORDER BY %(base)s.id)
            FROM %(from_clause)s
            %(join_sql)s
            WHERE (%(where_sql)s)
              AND %(text_sql)s IS NOT NULL
              AND char_length(%(text_sql)s) > 0
            GROUP BY %(group_cols)s
            HAVING count(*) > 1
            """,
            base=SQL.identifier(alias),
            from_clause=query.from_clause,
            join_sql=join_sql,
            where_sql=where_sql,
            text_sql=text_sql,
            group_cols=group_cols,
        )
        self.env.cr.execute(stmt)
        return [row[0] for row in self.env.cr.fetchall() if row and row[0]]

    def _sync_model_groups(self, clusters):
        group_model = self.env["data_merge.group"].with_context(active_test=False)
        record_model = self.env["data_merge.record"].with_context(active_test=False)
        matched_ids = set().union(*clusters) if clusters else set()

        existing_groups = group_model.search([("model_id", "=", self.id)])
        for grp in existing_groups:
            rows = grp.record_ids
            stale = rows.filtered(lambda r: not r.is_discarded and r.res_id not in matched_ids)
            if stale:
                stale.unlink()
            remaining = grp.record_ids
            active_left = remaining.filtered(lambda r: not r.is_discarded)
            discarded_left = remaining.filtered("is_discarded")
            if len(active_left) < 2 and not discarded_left:
                grp.unlink()
            elif active_left and not active_left.filtered("is_master"):
                grp._elect_master_record()

        existing_groups = group_model.search([("model_id", "=", self.id)])
        known = [(grp, set(grp.record_ids.mapped("res_id"))) for grp in existing_groups]
        threshold = self.similarity_threshold or 0

        for member_ids in clusters:
            cand = set(member_ids)
            if any(known_set >= cand for _grp, known_set in known):
                continue
            target_entry = next(((g, s) for g, s in known if s and s < cand), None)
            if target_entry:
                grp, known_set = target_entry
                extras = sorted(cand - known_set)
                record_model.create([{"group_id": grp.id, "res_id": rid} for rid in extras])
                grp._compute_similarity()
                if (
                    not grp.record_ids.filtered("is_discarded")
                    and grp.similarity * 100.0 < threshold
                ):
                    known = [(g, s) for g, s in known if g.id != grp.id]
                    grp.unlink()
                else:
                    known_set.update(extras)
                    if not grp.record_ids.filtered(lambda r: r.is_master and not r.is_discarded):
                        grp._elect_master_record()
            else:
                grp = group_model.create({"model_id": self.id})
                record_model.create([{"group_id": grp.id, "res_id": rid} for rid in member_ids])
                grp._compute_similarity()
                if grp.similarity * 100.0 < threshold:
                    grp.unlink()
                    continue
                grp._elect_master_record()
                known.append((grp, cand))

    def _run_automatic_merges(self, batch_commits=False):
        cutoff = (self.similarity_threshold or 0) / 100.0
        group_model = self.env["data_merge.group"]
        while True:
            batch = group_model.search(
                [("model_id", "=", self.id), ("active", "=", True), ("similarity", ">=", cutoff)],
                limit=AUTO_MERGE_CHUNK,
            )
            if not batch:
                break
            progressed = False
            for grp in batch:
                try:
                    outcome = grp.with_context(automatic_merge=True).merge_records()
                    if outcome.get("records_merged"):
                        progressed = True
                except UserError as exc:
                    _logger.warning("Skipping automatic merge for group %s: %s", grp.id, exc)
            if batch_commits:
                self.env.cr.commit()
            if not progressed:
                break

    def find_duplicates(self, batch_commits=False):
        merge_lists = _read_bool_param(self.env, "data_merge.merge_lists", default=True)
        multi_company = self.env["res.company"].sudo().search_count([]) > 1

        for cfg in self:
            if not cfg.rule_ids or cfg.res_model_name not in self.env:
                continue
            if (
                any(r.match_mode == "accent" for r in cfg.rule_ids)
                and not self.env.registry.has_unaccent
            ):
                raise UserError(
                    _(
                        "Accent- and case-insensitive deduplication requires PostgreSQL's "
                        "'unaccent' extension."
                    )
                )
            target = self.env[cfg.res_model_name]
            base_domain = safe_eval(cfg.domain) if (cfg.domain or "").strip() else []
            has_company = "company_id" in target._fields and target._fields["company_id"].store
            company_scoped = (not cfg.mix_by_company) and has_company and multi_company

            raw = []
            for rule in cfg.rule_ids.sorted("sequence"):
                raw.extend(cfg._query_rule_clusters(target, rule, base_domain, company_scoped))

            clusters = _consolidate_clusters(raw, merge_overlapping=merge_lists)
            cfg._sync_model_groups(clusters)
            if batch_commits:
                self.env.cr.commit()
            if cfg.merge_mode == "automatic" and not self.env.context.get(
                "manual_find_duplicates_trigger"
            ):
                cfg._run_automatic_merges(batch_commits=batch_commits)
        return True

    def open_records(self):
        cfg = self.ensure_one() or self
        return _load_panel_action(
            cfg.env, ACTIVE_MERGE_ACTION_XMLID, "searchpanel_default_model_id", cfg.id
        )

    def action_find_duplicates(self):
        cfg = self.ensure_one() or self
        cfg.with_context(manual_find_duplicates_trigger=True).find_duplicates()
        return cfg.open_records()

    def refresh_duplicates_records(self):
        active_rules = self.search(
            [("is_contextual_merge_action", "=", False), ("active", "=", True)]
        )
        active_rules.with_context(manual_find_duplicates_trigger=True).find_duplicates(
            batch_commits=False
        )
        return _load_panel_action(
            self.env,
            ACTIVE_MERGE_ACTION_XMLID,
            "searchpanel_default_model_id",
            self.env.context.get("model_id"),
        )

    def _send_notification(self, delta):
        now = fields.Datetime.now()
        cutoff = now - delta
        menu = self.env.ref("data_recycle.menu_data_cleaning_root", raise_if_not_found=False)
        menu_id = menu.id if menu else 0
        qweb = self.env["ir.qweb"]
        rec_model = self.env["data_merge.record"]
        for cfg in self:
            if not cfg.notify_user_ids:
                continue
            count = rec_model.search_count(
                [("model_id", "=", cfg.id), ("active", "=", True), ("create_date", ">=", cutoff)]
            )
            if not count:
                continue
            body = qweb._render(
                "data_cleaning.data_merge_duplicate",
                {
                    "records_count": count,
                    "res_model_label": cfg.name,
                    "merge_model_id": cfg.id,
                    "menu_id": menu_id,
                },
            )
            partner_ids = cfg.notify_user_ids.mapped("partner_id").ids
            self.env["mail.thread"].sudo().message_notify(
                partner_ids=partner_ids,
                subject=_("New duplicates detected for %s", cfg.name),
                body=body,
                model=self._name,
                res_id=cfg.id,
            )
            cfg.last_notification = now

    @api.model
    def _notify_new_duplicates(self):
        now = fields.Datetime.now()
        manuals = self.search(
            [
                ("active", "=", True),
                ("merge_mode", "=", "manual"),
                ("is_contextual_merge_action", "=", False),
                ("notify_user_ids", "!=", False),
            ]
        )
        for cfg in manuals:
            delta = _delta_for_period(cfg.notify_frequency or 1, cfg.notify_frequency_period)
            last_sent = cfg.last_notification or datetime(1970, 1, 1)
            if last_sent + delta <= now:
                cfg._send_notification(delta)

    @api.model
    def _cron_find_duplicates(self):
        active_rules = self.search(
            [("active", "=", True), ("is_contextual_merge_action", "=", False)]
        )
        active_rules.find_duplicates(batch_commits=False)
        self._notify_new_duplicates()
