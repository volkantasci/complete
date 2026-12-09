# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import fields

DEFAULT_MERGE_SPECS = (
    (
        "data_merge_model_res_partner",
        "Contact",
        "base.model_res_partner",
        "[('is_company', '=', False)]",
        (
            ("data_merge_rule_partner_name", "base.field_res_partner__name", 1),
            ("data_merge_rule_partner_vat", "base.field_res_partner__vat", 2),
            ("data_merge_rule_partner_email", "base.field_res_partner__email", 3),
            ("data_merge_rule_partner_ref", "base.field_res_partner__ref", 4),
        ),
    ),
    (
        "data_merge_model_res_partner_category",
        "Partner Tags",
        "base.model_res_partner_category",
        False,
        (("data_merge_rule_partner_category_name", "base.field_res_partner_category__name", 1),),
    ),
    (
        "data_merge_model_res_partner_industry",
        "Industry",
        "base.model_res_partner_industry",
        False,
        (
            ("data_merge_rule_partner_industry_name", "base.field_res_partner_industry__name", 1),
            (
                "data_merge_rule_partner_industry_full_name",
                "base.field_res_partner_industry__full_name",
                2,
            ),
        ),
    ),
    (
        "data_merge_model_res_country",
        "Country",
        "base.model_res_country",
        False,
        (("data_merge_rule_country_name", "base.field_res_country__name", 1),),
    ),
    (
        "data_merge_model_res_country_state",
        "Country State",
        "base.model_res_country_state",
        False,
        (("data_merge_rule_country_state_name", "base.field_res_country_state__name", 1),),
    ),
)

CONTEXTUAL_MODEL_XMLIDS = (
    "base.model_res_country",
    "base.model_res_country_state",
    "base.model_res_partner_category",
    "base.model_res_partner_industry",
)

DEFAULT_CLEANING_RULES = (
    ("data_cleaning_rule_partner_name", "base.field_res_partner__name", "trim", "superfluous", 1),
    ("data_cleaning_rule_partner_email", "base.field_res_partner__email", "trim", "all", 2),
    ("data_cleaning_rule_partner_vat", "base.field_res_partner__vat", "trim", "all", 3),
    ("data_cleaning_rule_partner_phone", "base.field_res_partner__phone", "phone", False, 4),
)

DEFAULT_CRON_SPECS = (
    (
        "ir_cron_find_duplicates",
        "Data Merge: Find Duplicate Records",
        "data_cleaning.model_data_merge_model",
        "model._cron_find_duplicates()",
        (1, 0),
    ),
    (
        "ir_cron_cleanup",
        "Data Merge: Cleanup Records",
        "data_cleaning.model_data_merge_group",
        "model._cron_cleanup()",
        (1, 30),
    ),
    (
        "ir_cron_clean_records",
        "Data Cleaning: Clean Records",
        "data_cleaning.model_data_cleaning_model",
        "model._cron_clean_records()",
        (3, 0),
    ),
)


def _ensure_xml_record(env, xml_name, model_name, vals, pending_xmlids):
    full_id = f"data_cleaning.{xml_name}"
    existing = env.ref(full_id, raise_if_not_found=False)
    if existing:
        return existing
    rec = env[model_name].sudo().with_context(install_mode=True).create(vals)
    pending_xmlids.append({"xml_id": full_id, "record": rec, "noupdate": True})
    return rec


def _install_default_records(env):
    pending = []
    for xml_name, label, model_ref, domain_expr, rules in DEFAULT_MERGE_SPECS:
        vals = {"name": label, "res_model_id": env.ref(model_ref).id}
        if domain_expr:
            vals["domain"] = domain_expr
        cfg = _ensure_xml_record(env, xml_name, "data_merge.model", vals, pending)
        for rule_xml, field_ref, seq in rules:
            rvals = {
                "model_id": cfg.id,
                "field_id": env.ref(field_ref).id,
                "match_mode": "exact",
                "sequence": seq,
            }
            _ensure_xml_record(env, rule_xml, "data_merge.rule", rvals, pending)

    clean_cfg = _ensure_xml_record(
        env,
        "data_cleaning_model_res_partner",
        "data_cleaning.model",
        {"name": "Contact", "res_model_id": env.ref("base.model_res_partner").id},
        pending,
    )
    for rule_xml, field_ref, action_key, trim_mode, seq in DEFAULT_CLEANING_RULES:
        rvals = {
            "cleaning_model_id": clean_cfg.id,
            "field_id": env.ref(field_ref).id,
            "action": action_key,
            "sequence": seq,
        }
        if trim_mode:
            rvals["action_trim"] = trim_mode
        _ensure_xml_record(env, rule_xml, "data_cleaning.rule", rvals, pending)

    tomorrow = fields.Datetime.now() + timedelta(days=1)
    for cron_xml, caption, model_ref, expr, (hour, minute) in DEFAULT_CRON_SPECS:
        run_at = tomorrow.replace(hour=hour, minute=minute, second=0, microsecond=0)
        cvals = {
            "name": caption,
            "model_id": env.ref(model_ref).id,
            "state": "code",
            "code": expr,
            "interval_number": 1,
            "interval_type": "days",
            "nextcall": run_at,
        }
        _ensure_xml_record(env, cron_xml, "ir.cron", cvals, pending)

    if pending:
        env["ir.model.data"].sudo()._update_xmlids(pending)

    ctx_models = env["ir.model"].browse([env.ref(xid).id for xid in CONTEXTUAL_MODEL_XMLIDS])
    ctx_models.action_merge_contextual_enable()
