# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import unicodedata
from datetime import datetime

from odoo import _, api, fields, models
from odoo.exceptions import UserError

CLEANUP_BATCH = 100
SKIP_SNAPSHOT_FIELDS = frozenset(
    {
        "id",
        "create_uid",
        "create_date",
        "write_uid",
        "write_date",
        "__last_update",
        "display_name",
        "parent_path",
        "password",
        "activity_ids",
        "message_ids",
        "message_follower_ids",
    }
)


def _fold_accents(value):
    decomposed = unicodedata.normalize("NFKD", value or "")
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return stripped.lower()


def _stringify_field_value(record, fname):
    field = record._fields[fname]
    val = record[fname]
    if val in (False, None, ""):
        return ""
    if field.type == "boolean":
        return record.env._("Yes") if val else record.env._("No")
    if field.type == "selection":
        sel = field._description_selection(record.env)
        return str(dict(sel or ()).get(val, val))
    if field.type == "many2one":
        return val.display_name or ""
    if field.type in ("many2many", "one2many"):
        return ", ".join(str(lbl) for lbl in val.mapped("display_name") if lbl)
    return str(val)


def _snapshot_fields(record):
    pairs = []
    for fname, field in record._fields.items():
        if fname in SKIP_SNAPSHOT_FIELDS or fname in models.MAGIC_COLUMNS or not field.store:
            continue
        if field.type in ("binary", "one2many", "many2many", "properties", "properties_definition"):
            continue
        rendered = _stringify_field_value(record, fname)
        if rendered:
            pairs.append((field.string or fname, rendered))
    return pairs


def _merge_company_dependent_jsonb(env, destination, sources):
    if not sources:
        return
    from odoo.tools import SQL

    for fname, field in destination._fields.items():
        if not (field.company_dependent and field.store):
            continue
        env.cr.execute(
            SQL(
                """
                WITH ordered_src AS (
                    SELECT %(col)s AS payload
                    FROM %(tbl)s
                    WHERE id IN %(src_ids)s
                    ORDER BY id
                ), merged_src AS (
                    SELECT jsonb_object_agg(kv.key, kv.value) AS payload
                    FROM ordered_src, jsonb_each(ordered_src.payload) AS kv
                )
                UPDATE %(tbl)s
                SET %(col)s = merged_src.payload || COALESCE(%(tbl)s.%(col)s, '{}'::jsonb)
                FROM merged_src
                WHERE id = %(dst_id)s AND merged_src.payload IS NOT NULL
                """,
                tbl=SQL.identifier(destination._table),
                col=SQL.identifier(fname),
                src_ids=tuple(sources.ids),
                dst_id=destination.id,
            )
        )


def _avatar_endpoint(record):
    if "avatar_128" in record._fields:
        return f"/web/image/{record._name}/{record.id}/avatar_128"
    return False


class DmGroup(models.Model):
    _name = "data_merge.group"
    _description = "Deduplication Group"
    _order = "similarity desc, id desc"

    active = fields.Boolean("Active", default=True)
    model_id = fields.Many2one(
        "data_merge.model", "Deduplication Rule", ondelete="cascade", required=True
    )
    res_model_id = fields.Many2one(
        "ir.model", "Model", readonly=True, related="model_id.res_model_id", store=True
    )
    res_model_name = fields.Char(
        "Model Name", readonly=True, related="model_id.res_model_name", store=True
    )
    similarity = fields.Float(
        "Similarity", compute="_compute_similarity", readonly=True, store=True
    )
    divergent_fields = fields.Char("Divergent Fields", compute="_compute_similarity", store=True)
    record_ids = fields.One2many("data_merge.record", "group_id", "Records")

    @api.depends("model_id.name", "similarity")
    def _compute_display_name(self):
        for grp in self:
            pct = int(round((grp.similarity or 0.0) * 100))
            grp.display_name = f"{grp.model_id.name or ''} - Similarity: {pct}%"

    @api.depends("res_model_name", "record_ids", "record_ids.res_id", "record_ids.is_discarded")
    def _compute_similarity(self):
        for grp in self:
            if not grp.res_model_name or grp.res_model_name not in self.env:
                grp.similarity = 1.0
                grp.divergent_fields = ""
                continue
            target = self.env[grp.res_model_name].with_context(active_test=False)
            res_ids = grp.record_ids.mapped("res_id")
            records = target.browse(res_ids).exists()
            char_fields = [
                fname
                for fname, fld in target._fields.items()
                if fld.type == "char" and fld.store and fname not in ("password", "parent_path")
            ]
            if len(records) < 2 or not char_fields:
                grp.similarity = 1.0
                grp.divergent_fields = ""
                continue
            identical = 0
            divergent = []
            for fname in char_fields:
                vals = {(rec[fname] or "") for rec in records}
                if len(vals) <= 1:
                    identical += 1
                else:
                    divergent.append(fname)
            grp.similarity = min(1.0, identical / len(char_fields))
            grp.divergent_fields = ",".join(sorted(divergent))

    def _elect_method(self, records):
        return records.sorted(key=lambda r: (r.create_date or datetime.max, r.id))[:1]

    def _get_elect_master_method(self):
        grp = self.ensure_one() or self
        target = grp.env[grp.res_model_name]
        return getattr(target, "_elect_method", grp._elect_method)

    def _elect_master_record(self):
        for grp in self:
            candidates = grp.record_ids.filtered(lambda r: not r.is_discarded)
            if not candidates:
                grp.record_ids.write({"is_master": False})
                continue
            target = self.env[grp.res_model_name].with_context(active_test=False)
            records = target.browse(candidates.mapped("res_id")).exists()
            if not records:
                continue
            chosen = grp._get_elect_master_method()(records)
            chosen_id = chosen[:1].id
            for row in grp.record_ids:
                want = row.res_id == chosen_id and not row.is_discarded
                if row.is_master != want:
                    row.with_context(skip_master_reset=True).write({"is_master": want})

    def _log_merge(self, master, sources, snapshots, archived):
        if "mail.thread" not in self.env or not hasattr(master, "message_post"):
            return
        qweb = self.env["ir.qweb"]
        for src in sources:
            body = qweb._render(
                "data_cleaning.data_merge_main",
                {
                    "res_model": master._name,
                    "source_id": src.id,
                    "source_name": src.display_name or str(src.id),
                    "is_archived": archived,
                    "snapshot": snapshots.get(src.id, []),
                },
            )
            master.message_post(body=body, subtype_xmlid="mail.mt_note")
            if archived and hasattr(src, "message_post"):
                src_body = qweb._render(
                    "data_cleaning.data_merge_merged",
                    {
                        "res_model": master._name,
                        "master_id": master.id,
                        "master_name": master.display_name or str(master.id),
                    },
                )
                src.message_post(body=src_body, subtype_xmlid="mail.mt_note")

    def _post_merge(self, sources):
        grp = self.ensure_one() or self
        target = grp.env[grp.res_model_name]
        archive_ok = grp.model_id.removal_mode == "archive" and "active" in target._fields
        sources.sudo().write({"active": False}) if archive_ok else sources.sudo().unlink()

    def _merge_method(self, destination, sources, master_row):
        master_row._update_foreign_keys(destination, sources)
        master_row._merge_additional_models(destination, sources)
        master_row._merge_mail_followers(destination, sources)
        _merge_company_dependent_jsonb(self.env, destination, sources)
        self._recompute_stored_computed_fields(destination)

    @api.model
    def _recompute_stored_computed_fields(self, destination):
        """Invalidate cache and queue every stored computed field for recompute."""
        self.env.invalidate_all()
        for fld in destination._fields.values():
            if fld.store and fld.compute:
                self.env.add_to_compute(fld, destination)
        self.env.flush_all()

    def merge_records(self, records=None):
        total_merged = 0
        back_to_model = False
        for grp in self:
            is_contextual = grp.model_id.is_contextual_merge_action
            pool = (
                records.filtered(lambda r, g=grp: r.group_id == g) if records else grp.record_ids
            ).filtered(lambda r: not r.is_discarded and not r.is_deleted)
            if len(pool) < 2:
                continue
            master_row = pool.filtered("is_master")[:1] or pool[0]
            source_rows = pool - master_row
            target = self.env[grp.res_model_name].with_context(active_test=False)
            master = target.browse(master_row.res_id).exists()
            sources = target.browse(source_rows.mapped("res_id")).exists()
            if not master or not sources:
                continue

            snapshots = {src.id: _snapshot_fields(src) for src in sources}
            should_archive = grp.model_id.removal_mode == "archive" and "active" in target._fields
            if hasattr(target, "_merge_method"):
                outcome = target._merge_method(master, sources)
                if isinstance(outcome, dict) and outcome.get("error"):
                    if self.env.context.get("automatic_merge"):
                        return {"records_merged": total_merged, "back_to_model": False}
                    raise UserError(outcome["error"])
                if not isinstance(outcome, dict) or outcome.get("log_chatter", False):
                    grp._log_merge(master, sources, snapshots, archived=should_archive)
                if not isinstance(outcome, dict) or outcome.get("post_merge", True):
                    grp._post_merge(sources)
            else:
                grp._merge_method(master, sources, master_row)
                grp._log_merge(master, sources, snapshots, archived=should_archive)
                grp._post_merge(sources)

            total_merged += len(sources)
            back_to_model = back_to_model or is_contextual
            source_rows.unlink()
            remaining = grp.record_ids
            active_left = remaining.filtered(lambda r: not r.is_discarded)
            discarded_left = remaining.filtered("is_discarded")
            if len(active_left) < 2:
                active_left.unlink()
                if not discarded_left:
                    grp.unlink()
        return {"records_merged": total_merged, "back_to_model": back_to_model}

    @api.model
    def merge_multiple_records(self, group_records):
        merged = 0
        go_back = False
        rec_model = self.env["data_merge.record"]
        for gid_key, rec_ids in (group_records or {}).items():
            grp = self.browse(int(gid_key)).exists()
            if not grp:
                continue
            rows = rec_model.browse(rec_ids).exists() if rec_ids else None
            outcome = grp.merge_records(records=rows)
            merged += outcome.get("records_merged", 0)
            go_back = go_back or bool(outcome.get("back_to_model"))
        return {"records_merged": merged, "back_to_model": go_back}

    def discard_records(self, records=None):
        for grp in self:
            subset = (
                records.filtered(lambda r, g=grp: r.group_id == g) if records else grp.record_ids
            )
            subset.write({"is_discarded": True, "is_master": False})
            active_left = grp.record_ids.filtered(lambda r: not r.is_discarded)
            grp.active = bool(active_left)
            if active_left:
                grp._elect_master_record()
        return True

    def undiscard_records(self, records=None):
        for grp in self.with_context(active_test=False):
            subset = (
                records.with_context(active_test=False).filtered(lambda r, g=grp: r.group_id == g)
                if records
                else grp.record_ids.with_context(active_test=False)
            )
            subset.write({"is_discarded": False})
            grp.active = True
            if not grp.record_ids.filtered(lambda r: r.is_master and not r.is_discarded):
                grp._elect_master_record()
        return True

    def _cleanup(self):
        for grp in self.with_context(active_test=False):
            if grp.res_model_name not in self.env:
                grp.unlink()
                continue
            target = self.env[grp.res_model_name]
            has_active = "active" in target._fields
            rows = grp.record_ids.with_context(active_test=False)
            dead_rows = rows.filtered(
                lambda r, tgt=target, chk_act=has_active: (
                    not tgt.with_context(active_test=False).browse(r.res_id).exists()
                    or (chk_act and not tgt.with_context(active_test=False).browse(r.res_id).active)
                )
            )
            if dead_rows:
                dead_rows.unlink()
            left = grp.record_ids.with_context(active_test=False)
            active_left = left.filtered(lambda r: not r.is_discarded)
            discarded_left = left.filtered("is_discarded")
            if not left or (len(active_left) < 2 and not discarded_left):
                grp.unlink()
            elif len(active_left) == 1 and discarded_left:
                active_left.unlink()
                grp.active = False

    @api.model
    def _cron_cleanup(self, auto_commit=True):
        all_ids = self.with_context(active_test=False).search([]).ids
        for offset in range(0, len(all_ids), CLEANUP_BATCH):
            chunk = self.with_context(active_test=False).browse(
                all_ids[offset : offset + CLEANUP_BATCH]
            )
            chunk._cleanup()
            if auto_commit and not self.env.registry.in_test_mode():
                self.env.cr.commit()

    def get_merge_preview(self, record_id):
        grp = self.ensure_one() or self
        rec_model = grp.env["data_merge.record"].with_context(active_test=False)
        source_row = rec_model.browse(int(record_id)).exists()
        if not source_row or source_row.group_id != grp:
            raise UserError(_("Selected duplicate record could not be located in this group."))
        master_row = (
            grp.record_ids.filtered(lambda r: r.is_master and r != source_row)[:1]
            or (grp.record_ids - source_row)[:1]
        )
        target = grp.env[grp.res_model_name].with_context(active_test=False)
        master = target.browse(master_row.res_id).exists()
        source = target.browse(source_row.res_id).exists()
        if not master or not source:
            raise UserError(_("One of the records in this comparison no longer exists."))

        rule_rows = []
        matched_count = 0
        for rule in self.model_id.rule_ids.sorted("sequence"):
            fname = rule.field_id.name
            if fname not in target._fields:
                continue
            m_txt = _stringify_field_value(master, fname)
            s_txt = _stringify_field_value(source, fname)
            if m_txt and s_txt:
                is_match = (
                    _fold_accents(m_txt) == _fold_accents(s_txt)
                    if rule.match_mode == "accent"
                    else m_txt == s_txt
                )
            else:
                is_match = False
            if is_match:
                matched_count += 1
            rule_rows.append(
                {
                    "field": fname,
                    "label": target._fields[fname].string or fname,
                    "master_value": m_txt,
                    "source_value": s_txt,
                    "matched": is_match,
                }
            )

        custom_merged = (
            target._get_merge_result_values(master, source)
            if hasattr(target, "_get_merge_result_values")
            else {}
        )
        divergent_rows = []
        removed_count = 0
        for fname, fld in target._fields.items():
            if fname in SKIP_SNAPSHOT_FIELDS or fname in models.MAGIC_COLUMNS or not fld.store:
                continue
            if fld.type in (
                "binary",
                "one2many",
                "many2many",
                "properties",
                "properties_definition",
            ):
                continue
            m_txt = _stringify_field_value(master, fname)
            s_txt = _stringify_field_value(source, fname)
            if m_txt == s_txt:
                continue
            label = fld.string or fname
            if custom_merged and label in custom_merged:
                winner = str(custom_merged[label] or "")
                master_kept = bool(m_txt) and m_txt == winner
                source_kept = bool(s_txt) and not master_kept and s_txt == winner
            else:
                master_kept = bool(m_txt)
                source_kept = False
            if s_txt and not source_kept:
                removed_count += 1
            divergent_rows.append(
                {
                    "field": fname,
                    "label": label,
                    "master_value": m_txt,
                    "source_value": s_txt,
                    "master_kept": master_kept,
                    "source_kept": source_kept,
                }
            )

        relations = master_row._collect_relation_preview(master, source)
        total_moved = sum(item["source_count"] for item in relations)
        m_company = (
            master.parent_id.name if "parent_id" in target._fields and master.parent_id else False
        )
        s_company = (
            source.parent_id.name if "parent_id" in target._fields and source.parent_id else False
        )
        has_bare_name = "name" in target._fields
        m_title = (
            master.name if (m_company and has_bare_name and master.name) else master.display_name
        ) or str(master.id)
        s_title = (
            source.name if (s_company and has_bare_name and source.name) else source.display_name
        ) or str(source.id)
        return {
            "group_id": grp.id,
            "res_model": grp.res_model_name,
            "master_id": master.id,
            "source_id": source.id,
            "master_name": m_title,
            "source_name": s_title,
            "master_company_name": m_company,
            "source_company_name": s_company,
            "master_image_url": _avatar_endpoint(master),
            "source_image_url": _avatar_endpoint(source),
            "matched_count": matched_count,
            "total_rules": len(rule_rows),
            "removed_fields_count": removed_count,
            "moved_relations_count": total_moved,
            "deduplication_rule_mapping": rule_rows,
            "master_exclusive": divergent_rows,
            "merged_relations": relations,
        }
