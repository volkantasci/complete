# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import logging

import psycopg2
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import SQL, mute_logger, str2bool

_logger = logging.getLogger(__name__)
IGNORED_REF_PREFIXES = ("data_merge_", "data_cleaning_", "data_recycle_")
POLYMORPHIC_TARGETS = (
    ("ir.attachment", "res_model", "res_id"),
    ("mail.activity", "res_model", "res_id"),
    ("mail.message", "model", "res_id"),
    ("ir.model.data", "model", "res_id"),
)


def _fetch_incoming_fks(cr, target_table):
    cr.execute(
        """
        SELECT cls.relname AS src_table, att.attname AS src_col
        FROM pg_constraint con
        JOIN pg_class cls ON cls.oid = con.conrelid
        JOIN pg_class ref ON ref.oid = con.confrelid
        JOIN pg_attribute att ON att.attrelid = con.conrelid AND att.attnum = con.conkey[1]
        WHERE con.contype = 'f'
          AND array_length(con.conkey, 1) = 1
          AND ref.relname = %s
        ORDER BY cls.relname, att.attname
        """,
        [target_table],
    )
    rows = []
    for tbl, col in cr.fetchall():
        if tbl.startswith(IGNORED_REF_PREFIXES):
            continue
        rows.append((tbl, col))
    return rows


def _table_columns(cr, table_name):
    cr.execute(
        """
        SELECT attname
        FROM pg_attribute
        WHERE attrelid = %s::regclass AND attnum > 0 AND NOT attisdropped
        ORDER BY attnum
        """,
        [table_name],
    )
    return [row[0] for row in cr.fetchall()]


def _indexed_columns(cr, table_name):
    cr.execute(
        """
        SELECT a.attname
        FROM pg_index ix
        JOIN pg_class t ON t.oid = ix.indrelid
        JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = ix.indkey[0]
        WHERE t.relname = %s
        """,
        [table_name],
    )
    return {row[0] for row in cr.fetchall()}


class DmRecord(models.Model):
    _name = "data_merge.record"
    _description = "Deduplication Candidate Record"
    _order = "res_id desc"

    active = fields.Boolean(
        string="Active",
        compute="_compute_active",
        store=True,
    )
    group_id = fields.Many2one(
        comodel_name="data_merge.group",
        string="Record Group",
        required=True,
        index=True,
        ondelete="cascade",
    )
    model_id = fields.Many2one(
        comodel_name="data_merge.model",
        string="Model Rule",
        related="group_id.model_id",
        store=True,
        index=True,
    )
    res_model_id = fields.Many2one(
        comodel_name="ir.model",
        string="Model",
        related="group_id.res_model_id",
        store=True,
        index=True,
    )
    res_model_name = fields.Char(
        string="Model Technical Name",
        related="group_id.res_model_name",
        store=True,
    )
    res_id = fields.Many2oneReference(
        string="Record ID",
        model_field="res_model_name",
        index=True,
    )
    is_master = fields.Boolean(string="Is Master", default=False)
    is_discarded = fields.Boolean(string="Archived", default=False)
    is_deleted = fields.Boolean(string="Deleted", compute="_compute_target_metadata")
    name = fields.Char(string="Name", compute="_compute_target_metadata", search="_search_name")
    record_create_date = fields.Datetime(string="Created On", compute="_compute_target_metadata")
    record_create_uid = fields.Char(string="Created By", compute="_compute_target_metadata")
    record_write_date = fields.Datetime(
        string="Last updated on", compute="_compute_target_metadata"
    )
    record_write_uid = fields.Char(string="Last Updated By", compute="_compute_target_metadata")
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        compute="_compute_target_metadata",
        search="_search_company_id",
    )
    used_in = fields.Char(
        string="Used In",
        compute="_compute_used_in",
        store=True,
    )

    @api.depends("is_discarded", "res_id", "res_model_name")
    def _compute_active(self):
        for row in self:
            exists = bool(
                row.res_model_name
                and row.res_model_name in self.env
                and row.res_id
                and self.env[row.res_model_name]
                .sudo()
                .with_context(active_test=False)
                .browse(row.res_id)
                .exists()
            )
            row.active = exists and not row.is_discarded

    def _compute_target_metadata(self):
        by_model = {}
        for row in self:
            by_model.setdefault(row.res_model_name, self.env["data_merge.record"])
            by_model[row.res_model_name] |= row
        for model_name, batch in by_model.items():
            if not model_name or model_name not in self.env:
                for row in batch:
                    row.is_deleted = True
                    row.name = _("(Deleted Record #%s)", row.res_id or 0)
                    row.record_create_date = False
                    row.record_create_uid = ""
                    row.record_write_date = False
                    row.record_write_uid = ""
                    row.company_id = False
                continue
            target = self.env[model_name].sudo().with_context(active_test=False)
            has_company = "company_id" in target._fields
            found = {rec.id: rec for rec in target.browse(batch.mapped("res_id")).exists()}
            for row in batch:
                rec = found.get(row.res_id)
                if not rec:
                    row.is_deleted = True
                    row.name = _("(Deleted Record #%s)", row.res_id or 0)
                    row.record_create_date = False
                    row.record_create_uid = ""
                    row.record_write_date = False
                    row.record_write_uid = ""
                    row.company_id = False
                else:
                    row.is_deleted = False
                    row.name = rec.display_name or str(rec.id)
                    row.record_create_date = rec.create_date
                    row.record_create_uid = rec.create_uid.display_name or ""
                    row.record_write_date = rec.write_date
                    row.record_write_uid = rec.write_uid.display_name or ""
                    row.company_id = rec.company_id.id if has_company else False

    @api.model
    def _search_name(self, operator, value):
        self.env.flush_all()
        self.env.cr.execute(
            "SELECT DISTINCT res_model_name FROM data_merge_record WHERE res_model_name IS NOT NULL"
        )
        matched_ids = []
        for (model_name,) in self.env.cr.fetchall():
            if model_name not in self.env:
                continue
            self.env.cr.execute(
                "SELECT id, res_id FROM data_merge_record WHERE res_model_name = %s",
                [model_name],
            )
            pairs = self.env.cr.fetchall()
            target_ids = [rid for _id, rid in pairs if rid]
            if not target_ids:
                continue
            hits = set(
                self.env[model_name]
                .sudo()
                .with_context(active_test=False)
                .search([("id", "in", target_ids), ("display_name", operator, value)])
                .ids
            )
            matched_ids.extend(row_id for row_id, rid in pairs if rid in hits)
        return [("id", "in", matched_ids)]

    @api.model
    def _search_company_id(self, operator, value):
        if operator in ("=", "!="):
            values = [value]
            negate = operator == "!="
        elif operator in ("in", "not in"):
            values = list(value or [])
            negate = operator == "not in"
        else:
            return [(1, "=", 1)]

        include_false = any(v in (False, None) for v in values)
        int_ids = tuple(int(v) for v in values if v not in (False, None))

        self.env.flush_all()
        self.env.cr.execute("SELECT DISTINCT res_model_name FROM data_merge_record")
        matched = []
        for (model_name,) in self.env.cr.fetchall():
            if (
                not model_name
                or model_name not in self.env
                or "company_id" not in self.env[model_name]._fields
                or not self.env[model_name]._fields["company_id"].store
            ):
                if include_false:
                    self.env.cr.execute(
                        "SELECT id FROM data_merge_record "
                        "WHERE res_model_name IS NOT DISTINCT FROM %s",
                        [model_name],
                    )
                    matched.extend(r[0] for r in self.env.cr.fetchall())
                continue
            target_tbl = self.env[model_name]._table
            clauses = []
            if int_ids:
                clauses.append(SQL("t.company_id IN %s", int_ids))
            if include_false:
                clauses.append(SQL("t.company_id IS NULL"))
            if not clauses:
                continue
            cond = SQL(" OR ").join(clauses)
            self.env.cr.execute(
                SQL(
                    """
                    SELECT r.id
                    FROM data_merge_record r
                    LEFT JOIN %(tbl)s t ON t.id = r.res_id
                    WHERE r.res_model_name = %(mname)s AND (%(cond)s)
                    """,
                    tbl=SQL.identifier(target_tbl),
                    mname=model_name,
                    cond=cond,
                )
            )
            matched.extend(r[0] for r in self.env.cr.fetchall())
        return [("id", "not in" if negate else "in", matched)]

    @api.depends("res_id", "res_model_name")
    def _compute_used_in(self):
        param_rec = (
            self.env["ir.config_parameter"]
            .sudo()
            .search([("key", "=", "data_merge.compute_references")], limit=1)
        )
        enabled = (
            str2bool(param_rec.value, default=True)
            if param_rec and param_rec.value is not None
            else True
        )
        for row in self:
            if (
                not enabled
                or not row.res_model_name
                or row.res_model_name not in self.env
                or not row.res_id
            ):
                row.used_in = ""
                continue
            target = self.env[row.res_model_name]
            parts = []
            for ref in row._get_model_references(target):
                self.env.cr.execute(
                    SQL(
                        "SELECT count(*) FROM %(tbl)s WHERE %(col)s = %(rid)s",
                        tbl=SQL.identifier(ref["table"]),
                        col=SQL.identifier(ref["column"]),
                        rid=row.res_id,
                    )
                )
                cnt = self.env.cr.fetchone()[0]
                if cnt:
                    parts.append(f"{cnt} {ref['model_label']}")
            row.used_in = ", ".join(parts)

    @api.model_create_multi
    def create(self, vals_list):
        group_model = self.env["data_merge.group"].with_context(active_test=False)
        for vals in vals_list:
            rid = vals.get("res_id")
            gid = vals.get("group_id")
            if rid and gid:
                grp = group_model.browse(gid)
                mname = grp.res_model_name
                if (
                    mname in self.env
                    and not self.env[mname]
                    .sudo()
                    .with_context(active_test=False)
                    .browse(rid)
                    .exists()
                ):
                    raise ValidationError(
                        _("Cannot queue missing record #%s on model '%s'.", rid, mname)
                    )
        return super().create(vals_list)

    def write(self, vals):
        res = super().write(vals)
        if vals.get("is_master") is True and not self.env.context.get("skip_master_reset"):
            for row in self:
                siblings = row.group_id.record_ids.with_context(active_test=False).filtered(
                    lambda r, cur=row: r.id != cur.id and r.is_master
                )
                if siblings:
                    siblings.with_context(skip_master_reset=True).write({"is_master": False})
        return res

    def _get_model_references(self, target_model):
        table_map = {
            mdl._table: mname
            for mname, mdl in self.env.registry.items()
            if getattr(mdl, "_table", None) and not mdl._abstract and not mdl._transient
        }
        ir_labels = {
            m.model: m.name
            for m in self.env["ir.model"].sudo().search([("model", "in", list(table_map.values()))])
        }
        refs = []
        idx_cache = {}
        for tbl, col in _fetch_incoming_fks(self.env.cr, target_model._table):
            mname = table_map.get(tbl)
            if not mname or mname not in self.env:
                continue
            mdl = self.env[mname]
            fld = mdl._fields.get(col)
            if not fld or fld.type != "many2one" or not fld.store:
                continue
            if tbl not in idx_cache:
                idx_cache[tbl] = _indexed_columns(self.env.cr, tbl)
            if col not in idx_cache[tbl]:
                continue
            refs.append(
                {
                    "table": tbl,
                    "column": col,
                    "model": mname,
                    "model_label": ir_labels.get(mname, mname),
                    "field": col,
                }
            )
        return refs

    def _collect_relation_preview(self, master, source):
        target = self.env[master._name]
        items = []
        seen = set()
        for ref in self._get_model_references(target):
            key = (ref["model"], ref["field"])
            if key in seen:
                continue
            seen.add(key)
            self.env.cr.execute(
                SQL(
                    """
                    SELECT
                        count(*) FILTER (WHERE %(col)s = %(mid)s),
                        count(*) FILTER (WHERE %(col)s = %(sid)s)
                    FROM %(tbl)s
                    """,
                    tbl=SQL.identifier(ref["table"]),
                    col=SQL.identifier(ref["column"]),
                    mid=master.id,
                    sid=source.id,
                )
            )
            m_cnt, s_cnt = self.env.cr.fetchone()
            if m_cnt or s_cnt:
                items.append(
                    {
                        "model": ref["model"],
                        "model_label": ref["model_label"],
                        "field": ref["field"],
                        "master_count": int(m_cnt),
                        "source_count": int(s_cnt),
                        "master_domain": [(ref["field"], "=", master.id)],
                        "source_domain": [(ref["field"], "=", source.id)],
                    }
                )
        for poly_model, m_field, id_field in POLYMORPHIC_TARGETS[:2]:
            if poly_model not in self.env:
                continue
            pm = self.env[poly_model].sudo()
            m_cnt = pm.search_count([(m_field, "=", master._name), (id_field, "=", master.id)])
            s_cnt = pm.search_count([(m_field, "=", master._name), (id_field, "=", source.id)])
            if m_cnt or s_cnt:
                label = self.env["ir.model"]._get(poly_model).name or poly_model
                items.append(
                    {
                        "model": poly_model,
                        "model_label": label,
                        "field": id_field,
                        "master_count": int(m_cnt),
                        "source_count": int(s_cnt),
                        "master_domain": [(m_field, "=", master._name), (id_field, "=", master.id)],
                        "source_domain": [(m_field, "=", master._name), (id_field, "=", source.id)],
                    }
                )
        return items

    def _update_foreign_keys(self, destination, sources):
        if not sources:
            return
        self.env.flush_all()
        src_tuple = tuple(sources.ids)
        cr = self.env.cr
        for tbl, col in _fetch_incoming_fks(cr, destination._table):
            cols = _table_columns(cr, tbl)
            if len(cols) == 2 and "id" not in cols:
                other = cols[1] if cols[0] == col else cols[0]
                cr.execute(
                    SQL(
                        """
                        DELETE FROM %(tbl)s AS src_row
                        WHERE src_row.%(col)s IN %(src_ids)s
                          AND EXISTS (
                              SELECT 1 FROM %(tbl)s AS dst_row
                              WHERE dst_row.%(col)s = %(dst_id)s
                                AND dst_row.%(other)s IS NOT DISTINCT FROM src_row.%(other)s
                          )
                        """,
                        tbl=SQL.identifier(tbl),
                        col=SQL.identifier(col),
                        other=SQL.identifier(other),
                        src_ids=src_tuple,
                        dst_id=destination.id,
                    )
                )
                cr.execute(
                    SQL(
                        """
                        DELETE FROM %(tbl)s a
                        USING %(tbl)s b
                        WHERE a.ctid < b.ctid
                          AND a.%(col)s IN %(src_ids)s
                          AND b.%(col)s IN %(src_ids)s
                          AND a.%(other)s IS NOT DISTINCT FROM b.%(other)s
                        """,
                        tbl=SQL.identifier(tbl),
                        col=SQL.identifier(col),
                        other=SQL.identifier(other),
                        src_ids=src_tuple,
                    )
                )
                cr.execute(
                    SQL(
                        "UPDATE %(tbl)s SET %(col)s = %(dst_id)s WHERE %(col)s IN %(src_ids)s",
                        tbl=SQL.identifier(tbl),
                        col=SQL.identifier(col),
                        dst_id=destination.id,
                        src_ids=src_tuple,
                    )
                )
                continue

            try:
                with mute_logger("odoo.sql_db"), cr.savepoint():
                    cr.execute(
                        SQL(
                            "UPDATE %(tbl)s SET %(col)s = %(dst_id)s WHERE %(col)s IN %(src_ids)s",
                            tbl=SQL.identifier(tbl),
                            col=SQL.identifier(col),
                            dst_id=destination.id,
                            src_ids=src_tuple,
                        )
                    )
            except psycopg2.Error:
                for sid in sources.ids:
                    cr.execute(
                        SQL(
                            "SELECT ctid FROM %(tbl)s WHERE %(col)s = %(sid)s",
                            tbl=SQL.identifier(tbl),
                            col=SQL.identifier(col),
                            sid=sid,
                        )
                    )
                    for (row_ctid,) in cr.fetchall():
                        try:
                            with mute_logger("odoo.sql_db"), cr.savepoint():
                                cr.execute(
                                    SQL(
                                        "UPDATE %(tbl)s SET %(col)s = %(dst_id)s "
                                        "WHERE ctid = %(cid)s",
                                        tbl=SQL.identifier(tbl),
                                        col=SQL.identifier(col),
                                        dst_id=destination.id,
                                        cid=row_ctid,
                                    )
                                )
                        except psycopg2.Error as exc:
                            _logger.warning(
                                "Kept FK %s.%s row (%s) during merge: %s", tbl, col, sid, exc
                            )

    def _merge_additional_models(self, destination, sources):
        if not sources:
            return
        model_name = destination._name
        src_ids = sources.ids
        for poly_model, m_field, id_field in POLYMORPHIC_TARGETS:
            if poly_model not in self.env:
                continue
            rows = (
                self.env[poly_model]
                .sudo()
                .search([(m_field, "=", model_name), (id_field, "in", src_ids)])
            )
            for entry in rows:
                try:
                    with mute_logger("odoo.sql_db"), self.env.cr.savepoint():
                        entry.write({id_field: destination.id})
                        self.env.flush_all()
                except psycopg2.Error as exc:
                    _logger.warning(
                        "Skipped polymorphic move on %s#%s: %s", poly_model, entry.id, exc
                    )

        ref_fields = (
            self.env["ir.model.fields"]
            .sudo()
            .search([("ttype", "=", "reference"), ("store", "=", True)])
        )
        old_refs = [f"{model_name},{sid}" for sid in src_ids]
        new_ref = f"{model_name},{destination.id}"
        for rf in ref_fields:
            if rf.model not in self.env:
                continue
            mdl = self.env[rf.model]
            fld = mdl._fields.get(rf.name)
            if mdl._abstract or not fld or fld.compute is not None:
                continue
            linked = mdl.sudo().search([(rf.name, "in", old_refs)])
            if linked:
                linked.write({rf.name: new_ref})

    def _merge_mail_followers(self, destination, sources):
        if not sources or "mail.followers" not in self.env:
            return
        followers_env = self.env["mail.followers"].sudo()
        existing_partners = set(
            followers_env.search(
                [("res_model", "=", destination._name), ("res_id", "=", destination.id)]
            )
            .mapped("partner_id")
            .ids
        )
        src_followers = followers_env.search(
            [("res_model", "=", destination._name), ("res_id", "in", sources.ids)]
        )
        for flw in src_followers:
            pid = flw.partner_id.id
            if pid and pid not in existing_partners:
                try:
                    with mute_logger("odoo.sql_db"), self.env.cr.savepoint():
                        flw.write({"res_id": destination.id})
                        self.env.flush_all()
                    existing_partners.add(pid)
                except psycopg2.Error:
                    flw.unlink()
            else:
                flw.unlink()

    def open_record(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": self.res_model_name,
            "res_id": self.res_id,
            "views": [(False, "form")],
            "context": {"create": False, "edit": False},
        }

    def action_merge_details(self):
        self.ensure_one()
        return {
            "type": "ir.actions.client",
            "tag": "data_merge_details_dialog",
            "params": {
                "group_id": self.group_id.id,
                "record_id": self.id,
            },
        }

    @api.model
    def action_deduplicates(self, records):
        if not records or len(records) < 2:
            raise UserError(_("Select at least two records before starting a manual merge."))
        model_name = records._name
        ir_model = self.env["ir.model"]._get(model_name)
        dm_model_env = self.env["data_merge.model"].with_context(active_test=False)
        ctx_cfg = dm_model_env.search(
            [("res_model_id", "=", ir_model.id), ("is_contextual_merge_action", "=", True)],
            limit=1,
        )
        if not ctx_cfg:
            ctx_cfg = dm_model_env.create(
                {
                    "name": _("%s (Manual Merge)", ir_model.name),
                    "res_model_id": ir_model.id,
                    "active": False,
                    "is_contextual_merge_action": True,
                }
            )
        old_rows = self.with_context(active_test=False).search(
            [("model_id", "=", ctx_cfg.id), ("res_id", "in", records.ids)]
        )
        old_groups = old_rows.mapped("group_id")
        old_rows.unlink()
        old_groups.filtered(lambda g: not g.record_ids).unlink()

        grp = self.env["data_merge.group"].create({"model_id": ctx_cfg.id})
        self.create([{"group_id": grp.id, "res_id": rid} for rid in records.ids])
        grp._elect_master_record()
        list_view = self.env.ref("data_cleaning.data_merge_record_view_list")
        search_view = self.env.ref("data_cleaning.data_merge_record_view_search_merge_action")
        return {
            "type": "ir.actions.act_window",
            "name": _("Deduplicate"),
            "res_model": "data_merge.record",
            "view_mode": "list",
            "views": [(list_view.id, "list")],
            "search_view_id": search_view.id,
            "domain": [("group_id", "=", grp.id)],
            "context": {"active_test": True},
        }

    def action_validate_merge(self):
        grouped = {}
        for row in self:
            grouped.setdefault(row.group_id.id, []).append(row.id)
        outcome = self.env["data_merge.group"].merge_multiple_records(grouped)
        if outcome.get("back_to_model"):
            return {"type": "ir.actions.act_window_close"}
        return {"type": "ir.actions.client", "tag": "soft_reload"}

    def action_discard_selected_records(self):
        for grp in self.mapped("group_id"):
            grp.discard_records(self.filtered(lambda r, g=grp: r.group_id == g))
        return {"type": "ir.actions.client", "tag": "soft_reload"}

    def action_undiscard_selected_records(self):
        rows = self.with_context(active_test=False)
        for grp in rows.mapped("group_id"):
            grp.undiscard_records(rows.filtered(lambda r, g=grp: r.group_id == g))
        return {"type": "ir.actions.client", "tag": "soft_reload"}
