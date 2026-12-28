# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64
import io
import zipfile
from xml.sax.saxutils import escape

from odoo import api, fields, models
from odoo.tools.safe_eval import safe_eval

DEFAULT_METADATA_MODELS = (
    "ir.model",
    "ir.model.fields",
    "ir.model.fields.selection",
    "res.groups",
    "ir.access",
    "ir.ui.view",
    "ir.actions.act_window",
    "ir.actions.act_window.view",
    "ir.actions.report",
    "ir.actions.server",
    "ir.ui.menu",
    "ir.filters",
    "ir.default",
    "report.paperformat",
    "base.automation",
    "mail.template",
    "sms.template",
    "studio.approval.rule",
    "ir.attachment",
)

PRESET_BUSINESS_MODELS = (
    "res.partner",
    "res.partner.category",
    "product.category",
    "product.template",
    "crm.stage",
    "project.project",
    "project.task.type",
)

AUTO_EXCLUDED_FIELDS = frozenset(
    {
        "id",
        "create_uid",
        "create_date",
        "write_uid",
        "write_date",
        "__last_update",
        "display_name",
        "message_ids",
        "message_follower_ids",
        "activity_ids",
        "website_message_ids",
    }
)

# Exported field lists per metadata model: only the fields listed here are serialized for the
# model (the rest of its stored fields are skipped).  A model missing from this mapping
# serializes every stored non-excluded field.  Text message templates export their body,
# language, model and name.
EXPORTED_MODEL_FIELDS = {
    "sms.template": frozenset({"body", "lang", "model", "name"}),
}

# Stored computed fields serialized in addition to the stored non-computed fields: server
# actions export their activity fields, mail-post autofollow flag and template links.
EXTRA_EXPORTED_COMPUTED_FIELDS = {
    "sms.template": frozenset({"model"}),
    "ir.actions.server": frozenset(
        {
            "activity_type_id",
            "activity_summary",
            "activity_date_deadline_range",
            "activity_date_deadline_range_type",
            "activity_user_type",
            "activity_user_field_name",
            "mail_post_autofollow",
            "template_id",
            "sms_template_id",
        }
    ),
}

# Relations that must never be serialized for a model: the target record has no meaningful
# external identifier or is recomputed by the consuming model.
NOT_EXPORTED_RELATIONS = {
    "ir.actions.server": frozenset(
        {
            "partner_ids",
            "activity_user_id",
            "activity_role_id",
            "activity_plan_id",
            "subtype_ids",
        }
    ),
}


def _is_field_exported(model_name, field_name, field_obj):
    """Return whether the field belongs to the model's exported field list."""
    if field_name in AUTO_EXCLUDED_FIELDS or not field_obj.store:
        return False
    if field_obj.type == "one2many":
        return False
    if field_name in NOT_EXPORTED_RELATIONS.get(model_name, ()):
        return False
    if field_obj.compute and field_name not in EXTRA_EXPORTED_COMPUTED_FIELDS.get(model_name, ()):
        return False
    whitelist = EXPORTED_MODEL_FIELDS.get(model_name)
    return whitelist is None or field_name in whitelist


class StudioExportModel(models.Model):
    _name = "studio.export.model"
    _description = "Studio Export Model Configuration"
    _order = "sequence asc, id asc"

    _unique_model = models.Constraint(
        "UNIQUE(model_id)",
        "Each model may only appear once in the Studio export configuration.",
    )

    sequence = fields.Integer(default=10)
    model_id = fields.Many2one(
        "ir.model",
        string="Model",
        required=True,
        ondelete="cascade",
        domain="[('transient', '=', False)]",
    )
    model_name = fields.Char(
        string="Model Name",
        related="model_id.model",
        store=True,
        readonly=True,
    )
    excluded_fields = fields.Many2many(
        "ir.model.fields",
        string="Excluded Fields",
        compute="_compute_excluded_fields",
        store=True,
        readonly=False,
    )
    domain = fields.Text(string="Domain", default="[]")
    records_count = fields.Char(string="Records", compute="_compute_records_count")
    is_demo_data = fields.Boolean(string="Demo Data", default=False)
    updatable = fields.Boolean(string="Updatable", default=False)
    include_attachment = fields.Boolean(string="Include Attachments", default=False)

    @api.depends("model_id")
    def _compute_excluded_fields(self):
        field_model = self.env["ir.model.fields"].sudo()
        for rec in self:
            if not rec.model_id:
                rec.excluded_fields = False
                continue
            candidates = field_model.search([("model_id", "=", rec.model_id.id)])
            excluded = candidates.filtered(
                lambda f: (
                    f.name in AUTO_EXCLUDED_FIELDS
                    or not f.store
                    or bool(f.compute)
                    or f.ttype == "one2many"
                )
            )
            rec.excluded_fields = excluded

    @api.depends("model_name", "domain")
    def _compute_records_count(self):
        for rec in self:
            if not rec.model_name or rec.model_name not in self.env:
                rec.records_count = "0"
                continue
            try:
                cnt = len(rec._get_exportable_records())
                rec.records_count = str(cnt)
            except Exception:
                rec.records_count = "0"

    def _get_exportable_records(self):
        self.ensure_one()
        if not self.model_name or self.model_name not in self.env:
            return self.env["ir.model"].browse()
        dom_str = (self.domain or "[]").strip() or "[]"
        dom = safe_eval(dom_str)
        return self.env[self.model_name].sudo().search(dom)

    @api.model
    def action_preset(self):
        """Populate recommended standard and custom manual models for export."""
        ir_model = self.env["ir.model"].sudo()
        existing_ids = set(self.search([]).mapped("model_id").ids)
        targets = ir_model.search(
            [
                ("transient", "=", False),
                "|",
                ("model", "in", list(PRESET_BUSINESS_MODELS)),
                ("state", "=", "manual"),
            ]
        )
        seq = 10
        for mrec in targets:
            if mrec.id in existing_ids or mrec.model not in self.env:
                continue
            if self.env[mrec.model].sudo().search_count([]) == 0:
                continue
            self.create(
                {
                    "sequence": seq,
                    "model_id": mrec.id,
                    "is_demo_data": mrec.state != "manual",
                }
            )
            seq += 10
        return True


def _serialize_field_xml(record, field_name, field_obj, xmlid_lookup, binary_files, warnings):
    val = record[field_name]
    if val is False or val is None:
        if field_obj.type == "boolean":
            return f'      <field name="{field_name}" eval="False"/>'
        return None
    if field_obj.type == "boolean":
        return f'      <field name="{field_name}" eval="True"/>'
    if field_obj.type in ("integer", "float", "monetary"):
        return f'      <field name="{field_name}" eval="{val!r}"/>'
    if field_obj.type == "many2one":
        ref_xmlid = xmlid_lookup(val._name, val.id)
        if not ref_xmlid:
            warnings.append(
                f"Skipped reference {record._name}({record.id}).{field_name} "
                f"-> {val._name}({val.id})"
            )
            return None
        return f'      <field name="{field_name}" ref="{escape(ref_xmlid)}"/>'
    if field_obj.type == "many2many":
        refs = []
        for target in val:
            ref_xmlid = xmlid_lookup(target._name, target.id)
            if ref_xmlid:
                refs.append(f"ref('{ref_xmlid}')")
            else:
                warnings.append(
                    f"Skipped M2M target {record._name}({record.id}).{field_name} "
                    f"-> {target._name}({target.id})"
                )
        if not refs:
            return None
        return f'      <field name="{field_name}" eval="[(6, 0, [{", ".join(refs)}])]"/>'
    if field_obj.type == "reference":
        # Serialize Reference fields via ref() when the referenced record has an XMLID
        if isinstance(val, models.BaseModel) and val.exists():
            ref_xmlid = xmlid_lookup(val._name, val.id)
            if ref_xmlid:
                eval_expr = f"'{val._name},%s' % ref('{ref_xmlid}')"
                return f'      <field name="{field_name}" eval="{eval_expr}"/>'
            warnings.append(
                f"Skipped reference {record._name}({record.id}).{field_name} "
                f"-> {val._name}({val.id})"
            )
            return None
        return None
    if field_obj.type == "binary":
        raw_bytes = val if isinstance(val, (bytes, bytearray)) else base64.b64decode(val)
        rel_path = (
            f"static/src/binary/{record._name.replace('.', '_')}_{record.id}_{field_name}.bin"
        )
        binary_files[rel_path] = bytes(raw_bytes)
        file_ref = f"studio_customization/{rel_path}"
        return f'      <field name="{field_name}" type="base64" file="{file_ref}"/>'
    text = str(val)
    return f'      <field name="{field_name}">{escape(text)}</field>'


def build_studio_export_zip(env, wizard):
    """Build an importable ``studio_customization`` ZIP archive (R9)."""
    imd_model = env["ir.model.data"].sudo()
    xmlid_cache = {}
    referenced_modules = {"base", "web_studio"}
    warnings = []
    binary_files = {}

    def resolve_xmlid(model_name, res_id):
        key = (model_name, res_id)
        if key in xmlid_cache:
            return xmlid_cache[key]
        row = imd_model.search([("model", "=", model_name), ("res_id", "=", res_id)], limit=1)
        if row:
            full = f"{row.module}.{row.name}"
            if row.module != "studio_customization":
                referenced_modules.add(row.module)
            xmlid_cache[key] = full
            return full
        xmlid_cache[key] = None
        return None

    # Order lines by metadata precedence
    order_rank = {m: idx for idx, m in enumerate(DEFAULT_METADATA_MODELS)}
    meta_lines = sorted(
        wizard.default_export_data,
        key=lambda ln: (order_rank.get(ln.model, 999), ln.res_id),
    )

    data_files = {}

    def _intra_model_sort_key(model_name, rec):
        if model_name == "ir.model.fields":
            return (1 if rec.ttype == "one2many" else 0, rec.id)
        if model_name == "ir.ui.view":
            return (1 if rec.inherit_id else 0, rec.priority, rec.id)
        if model_name == "ir.ui.menu":
            depth = 0
            cur = rec.parent_id
            while cur and depth < 12:
                depth += 1
                cur = cur.parent_id
            return (depth, rec.sequence, rec.id)
        return (0, rec.id)

    def render_records_xml(lines, noupdate=True):
        grouped = {}
        for ln in lines:
            grouped.setdefault(ln.model, []).append(ln)
        for model_name, model_lines in grouped.items():
            if model_name not in env:
                continue
            model_obj = env[model_name].sudo()
            resolved_pairs = []
            for ln in model_lines:
                rec = model_obj.browse(ln.res_id).exists()
                if not rec:
                    continue
                resolved_pairs.append((ln, rec))
            if not resolved_pairs:
                continue
            resolved_pairs.sort(key=lambda pair: _intra_model_sort_key(model_name, pair[1]))
            chunks = [
                '<?xml version="1.0" encoding="utf-8"?>',
                "<odoo>",
                f'  <data noupdate="{"1" if noupdate else "0"}">',
            ]
            for ln, rec in resolved_pairs:
                xmlid = ln.xmlid or f"studio_customization.{model_name.replace('.', '_')}_{rec.id}"
                chunks.append(f'    <record id="{escape(xmlid)}" model="{escape(model_name)}">')
                for fname, fobj in model_obj._fields.items():
                    if not _is_field_exported(model_name, fname, fobj):
                        continue
                    if model_name == "ir.ui.view" and fname in (
                        "arch_prev",
                        "arch_updated",
                        "arch_fs",
                    ):
                        continue
                    if model_name == "ir.model" and fname == "order":
                        # Custom ordering fields are created after ir.model in ir_model_fields.xml
                        order_val = str(rec.order or "")
                        if "x_" in order_val:
                            continue
                    line_xml = _serialize_field_xml(
                        rec, fname, fobj, resolve_xmlid, binary_files, warnings
                    )
                    if line_xml:
                        chunks.append(line_xml)
                chunks.append("    </record>")
            chunks.extend(["  </data>", "</odoo>"])
            filename = f"data/{model_name.replace('.', '_')}.xml"
            data_files[filename] = "\n".join(chunks)

    render_records_xml(meta_lines, noupdate=True)

    demo_files = {}
    if wizard.include_additional_data and wizard.additional_export_data:
        extra_data = wizard.additional_export_data.filtered(lambda ln: not ln.is_demo_data)
        extra_demo = (
            wizard.additional_export_data.filtered("is_demo_data")
            if wizard.include_demo_data
            else wizard.additional_export_data.browse()
        )
        if extra_data:
            render_records_xml(extra_data, noupdate=True)
        if extra_demo:
            grouped_demo = {}
            for ln in extra_demo:
                grouped_demo.setdefault(ln.model, []).append(ln)
            for model_name, model_lines in grouped_demo.items():
                if model_name not in env:
                    continue
                model_obj = env[model_name].sudo()
                chunks = [
                    '<?xml version="1.0" encoding="utf-8"?>',
                    "<odoo>",
                    '  <data noupdate="1">',
                ]
                for ln in model_lines:
                    rec = model_obj.browse(ln.res_id).exists()
                    if not rec:
                        continue
                    xmlid = (
                        ln.xmlid
                        or f"studio_customization.demo_{model_name.replace('.', '_')}_{rec.id}"
                    )
                    chunks.append(f'    <record id="{escape(xmlid)}" model="{escape(model_name)}">')
                    for fname, fobj in model_obj._fields.items():
                        if not _is_field_exported(model_name, fname, fobj):
                            continue
                        line_xml = _serialize_field_xml(
                            rec, fname, fobj, resolve_xmlid, binary_files, warnings
                        )
                        if line_xml:
                            chunks.append(line_xml)
                    chunks.append("    </record>")
                chunks.extend(["  </data>", "</odoo>"])
                demo_files[f"demo/{model_name.replace('.', '_')}.xml"] = "\n".join(chunks)

    # Strip obvious transitive base dependency when other modules depend on it
    deps = sorted(m for m in referenced_modules if m and m != "studio_customization")
    if len(deps) > 1 and "base" in deps:
        deps = [d for d in deps if d != "base"]

    # Preserve topological dependency order (models -> fields -> groups -> access -> views -> ...)
    ordered_data_paths = list(data_files.keys())
    ordered_demo_paths = list(demo_files.keys())

    manifest_body = (
        "{\n"
        '    "name": "Studio Customizations",\n'
        '    "version": "20.0.1.0",\n'
        '    "category": "Studio",\n'
        '    "description": "Exported Studio customizations.",\n'
        '    "author": "Complete contributors",\n'
        '    "license": "AGPL-3",\n'
        f'    "depends": {deps!r},\n'
        f'    "data": {ordered_data_paths!r},\n'
        f'    "demo": {ordered_demo_paths!r},\n'
        '    "application": False,\n'
        "}\n"
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("studio_customization/__manifest__.py", manifest_body)
        zf.writestr("studio_customization/__init__.py", "")
        for rel_path in ordered_data_paths:
            zf.writestr(f"studio_customization/{rel_path}", data_files[rel_path])
        for rel_path in ordered_demo_paths:
            zf.writestr(f"studio_customization/{rel_path}", demo_files[rel_path])
        for rel_path, raw in sorted(binary_files.items()):
            zf.writestr(f"studio_customization/{rel_path}", raw)
        if warnings:
            zf.writestr("studio_customization/warnings.txt", "\n".join(warnings) + "\n")
    return buf.getvalue()
