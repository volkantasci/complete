# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
def _field(env, model_name, fname):
    return env["ir.model.fields"]._get(model_name, fname).id


def _ensure_xml_record(env, module, xml_name, model_name, vals, pending):
    full_id = f"{module}.{xml_name}"
    existing = env.ref(full_id, raise_if_not_found=False)
    if existing:
        return existing
    rec = env[model_name].sudo().with_context(install_mode=True).create(vals)
    pending.append({"xml_id": full_id, "record": rec, "noupdate": True})
    return rec


def _seed_deduplication_rules(env):
    accent = "accent" if env.registry.has_unaccent else "exact"
    pending = []
    cfg = _ensure_xml_record(
        env,
        "data_merge_project",
        "data_merge_model_project_task",
        "data_merge.model",
        {
            "name": "Project Task",
            "res_model_id": env["ir.model"]._get("project.task").id,
            "similarity_threshold": 0,
        },
        pending,
    )
    for seq, (xml_name, fname) in enumerate(
        (
            ("data_merge_rule_project_task_name", "name"),
        ),
        start=1,
    ):
        _ensure_xml_record(
            env,
            "data_merge_project",
            xml_name,
            "data_merge.rule",
            {
                "model_id": cfg.id,
                "field_id": _field(env, "project.task", fname),
                "match_mode": accent,
                "sequence": seq,
            },
            pending,
        )
    if pending:
        env["ir.model.data"].sudo()._update_xmlids(pending)
