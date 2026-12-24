# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import ast

from odoo import api, fields, models
from odoo.exceptions import ValidationError


def _parse_domain_list(raw_domain: str) -> list:
    parsed = ast.literal_eval(raw_domain or "[]")
    if not isinstance(parsed, list):
        raise ValueError("Domain must evaluate to a list literal.")
    return parsed


class ReportAnnotation(models.Model):
    _name = "account.report.annotation"
    _description = "Accounting Report Line Annotation"
    _order = "date desc, id desc"

    _msg_unique = models.Constraint(
        "UNIQUE(message_id)",
        "Each chatter message can only link to a single report annotation.",
    )

    message_id = fields.Many2one(
        "mail.message", "Message", required=True, ondelete="cascade", index=True
    )
    date = fields.Date("Annotation Date", required=True, index=True)


class ReportHorizontalGroup(models.Model):
    _name = "account.report.horizontal.group"
    _description = "Accounting Report Horizontal Column Group"
    _order = "id asc"

    _name_uniq = models.Constraint(
        "UNIQUE(name)",
        "Another horizontal group already uses that name.",
    )

    name = fields.Char("Name", required=True, translate=True)
    rule_ids = fields.One2many(
        "account.report.horizontal.group.rule",
        "horizontal_group_id",
        "Rules",
        required=True,
        copy=True,
    )
    report_ids = fields.Many2many(
        "account.report",
        "account_report_horizontal_group_rel",
        "horizontal_group_id",
        "report_id",
        "Reports",
    )

    def _get_header_levels_data(self) -> list:
        grp = self.ensure_one() or self
        aml_fields = grp.env["account.move.line"]._fields
        active_cids = grp.env.companies.ids
        levels = []
        for rule in grp.rule_ids:
            fld = aml_fields.get(rule.field_name)
            comodel = getattr(fld, "comodel_name", None) if fld else None
            if not comodel:
                continue
            target = grp.env[comodel]
            try:
                dom = _parse_domain_list(rule.domain)
            except (ValueError, SyntaxError):
                dom = []
            if rule.field_name == "company_id":
                dom = [*dom, ("id", "in", active_cids)]
                recs = target.search(dom, order="name asc, id asc")
            elif (
                rule.field_name in ("journal_id", "journal_group_id")
                and "company_id" in target._fields
            ):
                dom = [*dom, "|", ("company_id", "=", False), ("company_id", "in", active_cids)]
                order_by = "sequence asc, id asc" if "sequence" in target._fields else "id asc"
                recs = target.search(dom, order=order_by)
            elif "company_id" in target._fields:
                dom = [*dom, "|", ("company_id", "=", False), ("company_id", "in", active_cids)]
                recs = target.search(dom, order="id asc")
            else:
                recs = target.search(dom, order="id asc")
            levels.append((rule.field_name, recs))
        return levels


class ReportHorizontalGroupRule(models.Model):
    _name = "account.report.horizontal.group.rule"
    _description = "Accounting Report Horizontal Group Rule"
    _order = "id asc"

    horizontal_group_id = fields.Many2one(
        "account.report.horizontal.group",
        "Horizontal Group",
        required=True,
        index=True,
        ondelete="cascade",
    )
    field_name = fields.Selection("_selection_field_name", "Field", required=True)
    domain = fields.Char("Domain", required=True, default="[]")
    res_model_name = fields.Char("Model", compute="_compute_res_model_name")

    @api.model
    def _selection_field_name(self) -> list:
        aml_fields = self.env["account.move.line"]._fields
        options = []
        for fname, fld in sorted(aml_fields.items()):
            searchable = (
                fld.store
                or bool(getattr(fld, "search", None))
                or bool(getattr(fld, "related", None))
            )
            if fld.type in ("many2one", "many2many") and searchable and fld.comodel_name:
                options.append((fname, fld.string or fname))
        return options

    @api.depends("field_name")
    def _compute_res_model_name(self) -> None:
        aml_fields = self.env["account.move.line"]._fields
        for rule in self:
            fld = aml_fields.get(rule.field_name)
            rule.res_model_name = fld.comodel_name if fld else False

    @api.constrains("domain")
    def _check_domain_syntax(self) -> None:
        for rule in self:
            try:
                _parse_domain_list(rule.domain)
            except (ValueError, SyntaxError) as exc:
                raise ValidationError(
                    self.env._(
                        "Rule domain '%(raw)s' could not be parsed: %(msg)s",
                        raw=rule.domain,
                        msg=exc,
                    )
                ) from exc


class ReportBudget(models.Model):
    _name = "account.report.budget"
    _description = "Financial Report Budget"
    _order = "sequence asc, id asc"

    sequence = fields.Integer("Sequence", default=10)
    name = fields.Char("Name", required=True)
    item_ids = fields.One2many("account.report.budget.item", "budget_id", "Budget Items", copy=True)
    company_id = fields.Many2one(
        "res.company", "Company", required=True, default=lambda s: s.env.company, index=True
    )


class ReportBudgetItem(models.Model):
    _name = "account.report.budget.item"
    _description = "Financial Report Budget Entry"
    _order = "date asc, account_id asc, id asc"

    budget_id = fields.Many2one(
        "account.report.budget", "Budget", required=True, ondelete="cascade", index=True
    )
    account_id = fields.Many2one(
        "account.account", "Account", required=True, ondelete="cascade", index=True
    )
    date = fields.Date("Date", required=True, index=True)
    amount = fields.Float("Amount", required=True, default=0.0)


class TaxUnit(models.Model):
    _name = "account.tax.unit"
    _description = "Multi-Company Tax Unit"
    _order = "name asc, id asc"

    name = fields.Char("Name", required=True)
    country_id = fields.Many2one("res.country", "Country", required=True)
    vat = fields.Char("Tax ID", required=True)
    company_ids = fields.Many2many(
        "res.company",
        "account_tax_unit_company_rel",
        "tax_unit_id",
        "company_id",
        "Companies",
        required=True,
    )
    main_company_id = fields.Many2one("res.company", "Main Company", required=True)
    fpos_synced = fields.Boolean("Fiscal Positions Synced", compute="_compute_fpos_synced")

    @api.depends("company_ids", "main_company_id")
    def _compute_fpos_synced(self) -> None:
        for unit in self:
            unit.fpos_synced = bool(
                unit.main_company_id and unit.main_company_id in unit.company_ids
            )

    @api.constrains("company_ids", "main_company_id", "country_id")
    def _check_tax_unit_companies(self) -> None:
        for unit in self:
            if unit.main_company_id and unit.main_company_id not in unit.company_ids:
                raise ValidationError(
                    self.env._("The main company must belong to the tax unit member companies.")
                )
            foreign = unit.company_ids.filtered(
                lambda c, cid=unit.country_id: c.country_id and c.country_id != cid
            )
            if foreign:
                raise ValidationError(
                    self.env._(
                        "All companies in a tax unit must operate in %s.",
                        unit.country_id.display_name,
                    )
                )


class ReportSnapshot(models.Model):
    _name = "account.report.snapshot"
    _description = "Cached Accounting Report Snapshot"
    _order = "date desc, id desc"

    report_id = fields.Many2one(
        "account.report", "Report", required=True, ondelete="cascade", index=True
    )
    engine_func = fields.Char("Engine Function", required=True)
    engine_version = fields.Integer("Engine Version", required=True, default=1)
    serialized_options = fields.Json("Serialized Options")
    serialized_formulas_dict = fields.Json("Serialized Formulas")
    date_scope = fields.Char("Date Scope")
    company_id = fields.Many2one(
        "res.company", "Company", required=True, ondelete="cascade", index=True
    )
    date = fields.Date("Cutoff Date", index=True)
    groupby = fields.Char("Group By")
    result = fields.Json("Cached Result")
    invalidated = fields.Boolean("Invalidated", default=False, index=True)

    SUBENGINE_VERSIONS = {
        "gl_initial_balance": 2,
        "_report_engine_gl_initial_balance": 2,
        "partner_ledger_initial_balance": 2,
        "_report_engine_partner_ledger_initial_balance": 2,
        "tax_tags": 2,
        "_report_engine_tax_tags": 2,
        "account_codes": 4,
        "_report_engine_account_codes": 4,
    }

    @api.model
    def _purge_outdated_engine_snapshots(self) -> int:
        count = 0
        for engine_func, min_version in self.SUBENGINE_VERSIONS.items():
            old = self.sudo().search(
                [("engine_func", "=", engine_func), ("engine_version", "<", min_version)]
            )
            count += len(old)
            old.unlink()
        return count

    _snapshot_identity_uniq = models.UniqueIndex(
        "(report_id, engine_func, engine_version, date_scope, company_id, date, "
        "groupby, serialized_options, serialized_formulas_dict) NULLS NOT DISTINCT",
        "Duplicate accounting report snapshot.",
    )

    def init(self):
        self.env.cr.execute(
            """
            DELETE FROM account_report_snapshot
             WHERE id NOT IN (
                   SELECT MIN(id)
                     FROM account_report_snapshot
                    WHERE groupby IS NULL
                    GROUP BY report_id, engine_func, engine_version, date_scope,
                             company_id, date, serialized_options, serialized_formulas_dict
             ) AND groupby IS NULL
            """
        )
        super().init()

    @api.model
    def _register_hook(self):
        res = super()._register_hook()
        param = self.env["ir.config_parameter"].sudo().search(
            [("key", "=", "account_reports.snapshot_lock")], limit=1
        )
        if not param:
            self.env["ir.config_parameter"].sudo().set_str(
                "account_reports.snapshot_lock", "1970-01-01 00:00:00"
            )
        return res

    @api.model
    def _acquire_snapshot_lock(self):
        self.env.cr.execute(
            """
            UPDATE ir_config_parameter
               SET value = %s
             WHERE key = 'account_reports.snapshot_lock'
            """,
            (fields.Datetime.now().isoformat(sep=" "),),
        )
        if not self.env.cr.rowcount:
            self.env["ir.config_parameter"].sudo().set_str(
                "account_reports.snapshot_lock",
                fields.Datetime.now().isoformat(sep=" "),
            )
        return True

    @api.model
    def _cron_garbage_collect_snapshots(self):
        return True

    @api.model
    def _get_lock_date_for_all_users(self, company, soft_lock_date_field, at):
        """Latest effective lock date across the company and its ancestors, using the
        lock exceptions active at the given moment (all users)."""
        lock = None
        exc_env = self.env["account.lock_exception"].sudo()
        for comp in company.sudo().parent_ids:
            comp_lock = comp[soft_lock_date_field] or False
            if not comp_lock:
                continue
            exc = exc_env.search(
                [
                    ("state", "=", "active"),
                    (soft_lock_date_field, "<", comp_lock),
                    ("company_id", "=", comp.id),
                ],
                order="lock_date asc NULLS FIRST, id asc",
                limit=1,
            )
            if exc and (not exc.end_datetime or not at or exc.end_datetime >= at):
                value = exc.lock_date or False
                if value and (not lock or value > lock):
                    lock = value
            else:
                if not lock or comp_lock > lock:
                    lock = comp_lock
        return lock

    @api.model
    def _read_result_partitions(self, result):
        if not isinstance(result, dict):
            return result

        def _as_tuple(val):
            if isinstance(val, list):
                return tuple(_as_tuple(item) for item in val)
            return val

        out = {}
        for key, val in result.items():
            if key == "partitions":
                parts = []
                for part in val or []:
                    if isinstance(part, dict) and "key" in part:
                        part = {**part, "key": _as_tuple(part["key"])}
                    parts.append(part)
                out[key] = parts
            else:
                out[key] = val
        return out

    @api.model
    def _get_option_keys_to_remove_for_snapshot(self):
        return (
            "hide_0_lines",
            "growth_display",
            "export_format",
            "hide_growth_display_filter",
        )
