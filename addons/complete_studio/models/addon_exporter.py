# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Deterministic Odoo 20 addon ZIP exporter for Complete Studio blueprints."""

from __future__ import annotations

import io
import re
import zipfile
from xml.sax.saxutils import escape as xml_escape

SLUG_RE = re.compile(r"[^a-z0-9_]+")

PY_FIELD_MAP = {
    "char": "fields.Char",
    "text": "fields.Text",
    "html": "fields.Html",
    "integer": "fields.Integer",
    "float": "fields.Float",
    "boolean": "fields.Boolean",
    "date": "fields.Date",
    "datetime": "fields.Datetime",
    "selection": "fields.Selection",
    "many2one": "fields.Many2one",
}


def sanitize_slug(value: str, prefix: str = "x_") -> str:
    cleaned = SLUG_RE.sub("_", (value or "").strip().lower()).strip("_")
    cleaned = cleaned or "custom"
    if prefix and not cleaned.startswith(prefix):
        cleaned = f"{prefix}{cleaned}"
    return cleaned[:48]


def parse_selection_pairs(raw_options: str) -> list[tuple[str, str]]:
    """Parse newline- or comma-separated selection values ('key:Label' or 'Label')."""
    pairs: list[tuple[str, str]] = []
    tokens = [t.strip() for t in re.split(r"[\n,;]+", raw_options or "") if t.strip()]
    seen: set[str] = set()
    for token in tokens:
        if ":" in token:
            k, lbl = token.split(":", 1)
            key = sanitize_slug(k, prefix="")
            label = lbl.strip() or key
        else:
            key = sanitize_slug(token, prefix="")
            label = token
        if key and key not in seen:
            seen.add(key)
            pairs.append((key, label))
    return pairs or [("draft", "Draft"), ("done", "Done")]


def build_studio_app_zip(app) -> tuple[str, bytes]:
    """Generate an installable Odoo 20 addon ZIP archive from a complete.studio.app."""
    mod_name = sanitize_slug(app.technical_slug, prefix="studio_")
    model_name = app.model_technical_name
    class_name = "".join(part.capitalize() for part in mod_name.split("_"))

    depends = ["mail"] if app.use_chatter else ["base"]
    manifest = (
        "# Copyright 2026 Complete contributors\n"
        "# SPDX-License-Identifier: AGPL-3.0-only\n"
        "{\n"
        f'    "name": "{app.name}",\n'
        f'    "summary": "Exported from Complete Studio ({model_name})",\n'
        '    "version": "20.0.1.0.0",\n'
        '    "license": "AGPL-3",\n'
        f'    "depends": {depends!r},\n'
        '    "data": [\n'
        '        "security/ir.access.csv",\n'
        '        "views/app_views.xml",\n'
        "    ],\n"
        '    "installable": True,\n'
        '    "application": True,\n'
        "}\n"
    )

    # Model file
    field_lines = []
    for fld in app.field_ids.sorted(key=lambda f: (f.sequence, f.id)):
        py_cls = PY_FIELD_MAP.get(fld.ttype, "fields.Char")
        args = [f'string="{fld.label}"']
        if fld.required:
            args.append("required=True")
        if fld.ttype == "selection":
            opts = parse_selection_pairs(fld.selection_options)
            args.append(f"selection={opts!r}")
        elif fld.ttype == "many2one" and fld.relation_model:
            args.append(f'comodel_name="{fld.relation_model}"')
        if fld.help_text:
            args.append(f'help="{fld.help_text}"')
        field_lines.append(f"    {fld.field_name} = {py_cls}({', '.join(args)})")

    inherit_line = (
        '    _inherit = ["mail.thread", "mail.activity.mixin"]\n' if app.use_chatter else ""
    )
    model_py = (
        "# Copyright 2026 Complete contributors\n"
        "# SPDX-License-Identifier: AGPL-3.0-only\n"
        "from odoo import fields, models\n\n\n"
        f"class {class_name}(models.Model):\n"
        f'    _name = "{model_name}"\n'
        f'    _description = "{app.name}"\n'
        f"{inherit_line}"
        '    _rec_name = "x_name"\n\n'
        '    x_name = fields.Char(string="Name", required=True)\n'
        + ("\n".join(field_lines) + "\n" if field_lines else "")
    )

    # Views XML
    list_cols = ['                <field name="x_name" />']
    form_cols = ['                        <field name="x_name" />']
    for fld in app.field_ids.sorted(key=lambda f: (f.sequence, f.id)):
        fname = xml_escape(fld.field_name)
        if fld.show_in_list:
            list_cols.append(f'                <field name="{fname}" />')
        form_cols.append(f'                        <field name="{fname}" />')
    chatter_tag = "                <chatter />\n" if app.use_chatter else ""
    title_esc = xml_escape(app.name)
    views_xml = (
        "<!-- Copyright 2026 Complete contributors -->\n"
        "<!-- SPDX-License-Identifier: AGPL-3.0-only -->\n"
        "<odoo>\n"
        f'    <record id="view_{mod_name}_list" model="ir.ui.view">\n'
        f'        <field name="name">{model_name}.list</field>\n'
        f'        <field name="model">{model_name}</field>\n'
        '        <field name="arch" type="xml">\n'
        f'            <list string="{title_esc}">\n'
        + "\n".join(list_cols)
        + "\n            </list>\n"
        "        </field>\n"
        "    </record>\n"
        f'    <record id="view_{mod_name}_form" model="ir.ui.view">\n'
        f'        <field name="name">{model_name}.form</field>\n'
        f'        <field name="model">{model_name}</field>\n'
        '        <field name="arch" type="xml">\n'
        f'            <form string="{title_esc}">\n'
        "                <sheet>\n"
        "                    <group>\n"
        + "\n".join(form_cols)
        + "\n                    </group>\n"
        "                </sheet>\n"
        f"{chatter_tag}"
        "            </form>\n"
        "        </field>\n"
        "    </record>\n"
        f'    <record id="action_{mod_name}" model="ir.actions.act_window">\n'
        f'        <field name="name">{title_esc}</field>\n'
        f'        <field name="res_model">{model_name}</field>\n'
        '        <field name="view_mode">list,form</field>\n'
        "    </record>\n"
        f'    <menuitem id="menu_{mod_name}_root" name="{title_esc}" '
        f'action="action_{mod_name}" sequence="{app.menu_sequence}" />\n'
        "</odoo>\n"
    )

    access_csv = (
        "id,name,model_id,group_id/id,operation,domain\n"
        f"access_{mod_name}_user,{model_name} user,{model_name},base.group_user,crud,\n"
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{mod_name}/__manifest__.py", manifest)
        zf.writestr(f"{mod_name}/__init__.py", "from . import models\n")
        zf.writestr(f"{mod_name}/models/__init__.py", f"from . import {mod_name}\n")
        zf.writestr(f"{mod_name}/models/{mod_name}.py", model_py)
        zf.writestr(f"{mod_name}/views/app_views.xml", views_xml)
        zf.writestr(f"{mod_name}/security/ir.access.csv", access_csv)
    return f"{mod_name}.zip", buf.getvalue()
