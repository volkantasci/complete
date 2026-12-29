# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Tests for the Turkish translation inventory and PO validator."""

from __future__ import annotations

from pathlib import Path

from tools.i18n_tools import (
    build_inventory,
    coverage,
    extract_module_terms,
    parse_po,
    validate_po_text,
)

HEADER = (
    'msgid ""\n'
    'msgstr ""\n'
    '"Project-Id-Version: Odoo Server 20.0\\n"\n'
    '"Language: tr\\n"\n'
    '"MIME-Version: 1.0\\n"\n'
    '"Content-Type: text/plain; charset=UTF-8\\n"\n'
    '"Content-Transfer-Encoding: 8bit\\n"\n'
    '"Plural-Forms: nplurals=2; plural=(n != 1);\\n"\n'
)


def po(body: str) -> str:
    return HEADER + body


def test_valid_po_passes():
    text = po('\n#. module: x\nmsgid "Hello"\nmsgstr "Merhaba"\n')
    assert validate_po_text(text) == []


def test_empty_msgstr_is_untranslated():
    text = po('\nmsgid "Hello"\nmsgstr ""\n')
    problems = validate_po_text(text)
    assert any("untranslated" in p for p in problems)


def test_fuzzy_entry_is_reported():
    text = po('\n#, fuzzy\nmsgid "Hello"\nmsgstr "Merhaba"\n')
    problems = validate_po_text(text)
    assert any("fuzzy" in p for p in problems)


def test_header_language_must_be_turkish():
    text = HEADER.replace("Language: tr", "Language: fr") + '\nmsgid "A"\nmsgstr "B"\n'
    problems = validate_po_text(text)
    assert any("Language must be tr" in p for p in problems)


def test_placeholder_mismatch_is_reported():
    text = po('\nmsgid "Hello %s"\nmsgstr "Merhaba"\n')
    problems = validate_po_text(text)
    assert any("placeholder mismatch" in p for p in problems)


def test_named_placeholder_parity():
    ok = po('\nmsgid "Hello %(name)s"\nmsgstr "Merhaba %(name)s"\n')
    assert validate_po_text(ok) == []
    bad = po('\nmsgid "Hello %(name)s"\nmsgstr "Merhaba %(user)s"\n')
    assert any("placeholder mismatch" in p for p in validate_po_text(bad))


def test_brace_and_tag_parity():
    assert validate_po_text(po('\nmsgid "Open {file}"\nmsgstr "{file} dosyasını aç"\n')) == []
    assert any(
        "brace placeholder mismatch" in p
        for p in validate_po_text(po('\nmsgid "Open {file}"\nmsgstr "Dosyayı aç"\n'))
    )
    assert validate_po_text(po('\nmsgid "<b>Title</b>"\nmsgstr "<b>Başlık</b>"\n')) == []
    assert any(
        "tag mismatch" in p
        for p in validate_po_text(po('\nmsgid "<b>Title</b>"\nmsgstr "Başlık"\n'))
    )


def test_newline_parity():
    problems = validate_po_text(po('\nmsgid "\\nHello"\nmsgstr "Merhaba"\n'))
    assert any("leading newline mismatch" in p for p in problems)


def test_prose_percent_is_not_a_placeholder():
    text = po('\nmsgid "white at 10 % opacity"\nmsgstr "%10 opaklıkta beyaz"\n')
    assert validate_po_text(text) == []


def test_plural_forms_must_be_complete():
    bad = po('\nmsgid "%d item"\nmsgid_plural "%d items"\nmsgstr[0] "%d öğe"\n')
    assert any("plural msgstr indices" in p for p in validate_po_text(bad))
    ok = po(
        '\nmsgid "%d item"\nmsgid_plural "%d items"\nmsgstr[0] "%d öğe"\n'
        'msgstr[1] "%d öğe"\n'
    )
    assert validate_po_text(ok) == []


def test_duplicate_msgid_is_reported():
    text = po('\nmsgid "A"\nmsgstr "B"\n\nmsgid "A"\nmsgstr "C"\n')
    assert any("duplicate entry" in p for p in validate_po_text(text))


def test_malformed_line_is_reported():
    problems = validate_po_text(po('\nwhat is this\n'))
    assert any("unrecognized PO line" in p for p in problems)


def _module(root: Path, name: str, files: dict[str, str], po_text: str | None = None) -> Path:
    module = root / "addons" / name
    module.mkdir(parents=True)
    (module / "__manifest__.py").write_text("{}\n")
    for rel, text in files.items():
        path = module / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    if po_text is not None:
        (module / "i18n").mkdir()
        (module / "i18n" / "tr.po").write_text(po_text)
    return module


def test_extractor_collects_python_js_xml_and_manifest(tmp_path):
    module = _module(tmp_path, "demo", {
        "__manifest__.py": "{'name': 'Demo', 'summary': 'Demo summary'}\n",
        "models/m.py": (
            "fields.Char(string='Label one', help='Help one')\n"
            "fields.Selection([('a', 'Choice A')], string='Kind')\n"
            "raise UserError(self.env._('Boom %s', x))\n"
        ),
        "static/src/app.js": "const t = _t('JS Label');\n",
        "static/src/tpl.xml": (
            "<templates><t t-name='x'><span title='Tip'>Body text</span></t></templates>\n"
        ),
        "views/v.xml": "<odoo><record><field name='name'>Record name</field>\n"
            "<button string=\"Press me\"/></record></odoo>\n",
        "README.md": "Demo README text\n",
    })
    terms = extract_module_terms(module)
    assert {"Label one", "Help one", "Choice A", "Kind", "Boom %s", "JS Label",
            "Tip", "Body text", "Record name", "Press me", "Demo", "Demo summary",
            "Demo README text"} <= terms


def test_inventory_tiers_and_exclusions(tmp_path):
    _module(tmp_path, "web_enterprise", {"README.md": "x\n"})
    _module(tmp_path, "documents_account", {"README.md": "x\n"})
    _module(tmp_path, "some_unknown", {"README.md": "x\n"})
    _module(tmp_path, "demo", {"README.md": "x\n"}, po_text=po('\nmsgid "A"\nmsgstr "B"\n'))
    rows = {row.module: row for row in build_inventory(tmp_path)}
    assert rows["web_enterprise"].tier == "T0"
    assert rows["web_enterprise"].has_po is False
    assert rows["documents_account"].tier == "excluded"
    assert rows["some_unknown"].tier == "T1"
    assert rows["demo"].has_po is True


def test_coverage_reports_missing_and_extra(tmp_path):
    module = _module(tmp_path, "demo", {
        "models/m.py": "x = self.env._('Shown')\ny = self.env._('Absent')\n"
    })
    po_path = tmp_path / "tr.po"
    po_path.write_text(po('\nmsgid "Shown"\nmsgstr "Görünen"\n\nmsgid "Other"\nmsgstr "Diğer"\n'))
    missing, extra, translated = coverage(tmp_path, module, po_path)
    assert missing == ["Absent"]
    assert extra == ["Other"]
    assert translated == 1


def test_parse_po_reads_flags_occurrences_and_plurals():
    text = po(
        '\n#. module: x\n#: code:addons/x/a.py:0\n#, fuzzy\n'
        'msgid "One"\nmsgstr "Bir"\n'
        '\nmsgid "%d cat"\nmsgid_plural "%d cats"\n'
        'msgstr[0] "%d kedi"\nmsgstr[1] "%d kedi"\n'
    )
    parsed = parse_po(text)
    assert [e.msgid for e in parsed.entries] == ["", "One", "%d cat"]
    one = parsed.entries[1]
    assert one.fuzzy is True
    assert one.occurrences == ["code:addons/x/a.py:0"]
    plural = parsed.entries[2]
    assert plural.msgid_plural == "%d cats"
    assert plural.msgstr_plural == {0: "%d kedi", 1: "%d kedi"}
