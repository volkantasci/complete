# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Translation inventory and PO validation for the Turkish localization track.

Subcommands (standard library only, no database, no Enterprise source):

  python -m tools.i18n_tools inventory
      Reproducible Turkish translation gap for the modules under addons/ and
      oca/. A module is listed as missing when it has no i18n/tr.po. Its
      translatable term count comes from a documented source extractor:
      Python _() / _lt() string literals (AST), JavaScript _t() calls, QWeb
      template text and translated attributes in static/src*/*.xml, the
      translated attributes of data/view XML (string, help, confirm,
      placeholder, title, aria-label, data-tooltip, ...), plus the manifest
      name/summary and the README module description. Modules are grouped in
      tiers: T0 (shell/accounting/factory daily use), T1 (other user-facing
      apps and bridges), T2 (small bridges, demo-only and developer tools).
      Modules that change in R1 batches 043/048 (plus mrp_account_enterprise,
      changed by batch 049) are marked excluded.

  python -m tools.i18n_tools validate FILE [FILE ...]
      Validates Turkish .po files without Odoo: PO syntax, header with
      "Language: tr", no untranslated or fuzzy entries, placeholder parity
      (%s, %(name)s, {name}, #{...}, {{...}}), HTML/XML tag parity, newline
      parity, and plural-form consistency (nplurals=2 with both forms).

  python -m tools.i18n_tools coverage MODULE FILE [--pot POT]
      Compares a tr.po against the module source extraction and reports
      missing and extra msgids. MODULE may be a name or a path
      (addons/mrp_workorder). --pot takes an Odoo 20 i18n export POT file as
      the authoritative term list (it also contains DB-derived terms such as
      model names and inherited field descriptions); without it, the
      documented source extractor is used.

  python -m tools.i18n_tools extract MODULE [--pot]
      Prints the source terms of one module, optionally as a POT listing.

The tool never reads Enterprise material and needs no Odoo database; the
inventory numbers are reproducible on any checkout of this repository.
"""

from __future__ import annotations

import argparse
import ast
import csv
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

# ---------------------------------------------------------------------------
# Tier lists and rollout exclusions
# ---------------------------------------------------------------------------

T0_MODULES = frozenset({
    "web_enterprise",
    "web_studio",
    "account_reports",
    "accountant",
    "account_accountant",
    "mrp_workorder",
    "mrp_mps",
    "mrp_plm",
    "mrp_account_enterprise",
    "quality",
    "quality_control",
    "quality_mrp",
    "maintenance_enterprise",
    "stock_barcode",
    "stock_barcode_mrp",
    "timesheet_grid",
    "planning",
    "planning_field_service",
    "project_enterprise",
})

# T2: small bridges, demo-only helpers and developer tools.
T2_MODULES = frozenset({
    "complete_ai_gateway",
    "complete_ocr",
    "complete_l10n_tr_rates",
    "databases",
    "databases_auth",
    "pos_settle_due",
    "product_unspsc",
    "test_timer",
    "test_web_gantt",
    "timer",
    "web_cohort",
    "web_grid",
    "web_map",
    "web_mobile",
    "pos_hr_mobile",
    "crm_helpdesk",
    "helpdesk_mail_plugin",
    "l10n_tr_nilvera_edispatch_quality",
    "l10n_tr_nilvera_einvoice_subscription_sale",
    "social_push_notifications",
})

# Modules changing in R1 batches 043/048 (or 049 for mrp_account_enterprise):
# excluded from the initial Turkish rollout until their strings are frozen.
EXCLUDED_EXACT = frozenset({
    "mrp_account_enterprise",
    "spreadsheet_edition",
    "spreadsheet_edition_account",
    "spreadsheet_dashboard_edition",
    "spreadsheet_dashboard_documents",
    "knowledge",
    "frontdesk",
    "whatsapp",
    "marketing_automation",
    "social",
    "sale_subscription",
    "voip",
    "pos_enterprise",
    "pos_restaurant_preparation_display",
})
EXCLUDED_PREFIXES = (
    "documents",
    "sign",
    "hr_recruitment_sign",
    "spreadsheet_edition",
    "website_helpdesk",
    "website_knowledge",
    "helpdesk",
    "pos_enterprise",
    "whatsapp",
    "social",
    "voip",
)

# ---------------------------------------------------------------------------
# Source term extraction
# ---------------------------------------------------------------------------

OWL_TRANSLATED_ATTRS = frozenset({
    "alt", "aria-label", "aria-placeholder", "aria-roledescription",
    "aria-valuetext", "data-tooltip", "label", "placeholder", "title",
})
XML_TRANSLATED_ATTRS = frozenset({
    "string", "add-label", "help", "sum", "avg", "confirm", "placeholder",
    "alt", "title", "aria-label", "aria-keyshortcuts", "aria-placeholder",
    "aria-roledescription", "aria-valuetext", "value_label", "data-tooltip",
    "label", "confirm-label", "cancel-label", "confirm-title",
})
SKIPPED_TAGS = frozenset({"script", "style", "title"})

ATTR_RE = re.compile(
    r"\b(" + "|".join(sorted(XML_TRANSLATED_ATTRS, key=len, reverse=True)) + r")"
    r'\s*=\s*"([^"]*)"',
    re.S,
)
JS_TERM_RE = re.compile(
    r"""\b_t\(\s*((?:'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"))""", re.S
)
def _clean_term(term: str) -> str | None:
    if not term:
        return None
    term = html.unescape(term)
    if not any(ch.isalpha() for ch in term):
        return None
    if term.startswith("{{") or "?." in term or "this." in term:
        return None
    return term


def _clean_attr_term(term: str) -> str | None:
    """Clean an XML attribute value; skip technical identifiers (for example group names)."""
    term = _clean_term(term.strip())
    if term is None:
        return None
    if " " not in term and "." in term:
        return None
    return term


def extract_python_terms(path: Path) -> set[str]:
    """Return _() / _lt() literals and translatable field/model declarations."""
    terms: set[str] = set()
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (SyntaxError, UnicodeDecodeError, OSError):
        return terms
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            name = None
            if isinstance(func, ast.Name):
                name = func.id
            elif isinstance(func, ast.Attribute):
                name = func.attr
            if name in ("_", "_lt") and node.args:
                arg = node.args[0]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    term = _clean_term(arg.value)
                    if term:
                        terms.add(term)
            if name in {
                "Char", "Text", "Html", "Binary", "Selection", "Many2one", "One2many",
                "Many2many", "Boolean", "Integer", "Float", "Monetary", "Date",
                "Datetime", "Image", "Json", "Reference", "Properties", "PropertiesDefinition",
            }:
                for keyword in node.keywords:
                    kw = keyword.arg
                    if kw in ("string", "help") and isinstance(keyword.value, ast.Constant):
                        value = keyword.value.value
                        if isinstance(value, str):
                            term = _clean_term(value.strip())
                            if term:
                                terms.add(term)
                    elif keyword.arg == "selection":
                        terms |= _selection_labels(keyword.value)
                if name == "Selection" and node.args:
                    terms |= _selection_labels(node.args[0])
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "_description":
                    if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                        term = _clean_term(node.value.value.strip())
                        if term:
                            terms.add(term)
            if isinstance(node.value, (ast.List, ast.Tuple)):
                for target in node.targets:
                    if isinstance(target, ast.Name) and "FORMAT" in target.id.upper():
                        terms |= _selection_labels(node.value)
    return terms


def _selection_labels(node: ast.AST) -> set[str]:
    """Return the label strings of a selection list of (key, label) tuples."""
    labels: set[str] = set()
    if not isinstance(node, (ast.List, ast.Tuple)):
        return labels
    for element in node.elts:
        if isinstance(element, (ast.Tuple, ast.List)) and len(element.elts) >= 2:
            label = element.elts[1]
            if isinstance(label, ast.Constant) and isinstance(label.value, str):
                term = _clean_term(label.value.strip())
                if term:
                    labels.add(term)
    return labels


def extract_javascript_terms(path: Path) -> set[str]:
    """Return _t() string-literal terms from a JavaScript file."""
    terms: set[str] = set()
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return terms
    for match in JS_TERM_RE.finditer(text):
        literal = match.group(1)
        try:
            value = ast.literal_eval(literal)
        except (ValueError, SyntaxError):
            continue
        if isinstance(value, str):
            term = _clean_term(value)
            if term:
                terms.add(term)
    return terms


def _qweb_terms_from_element(element: ET.Element, terms: set[str]) -> None:
    tag = element.tag.split("}")[-1]
    if tag.lower() in SKIPPED_TAGS or "t-js" in element.attrib:
        return
    if element.attrib.get("t-translation", "").strip() == "off":
        return
    if tag == "attribute" and element.attrib.get("name") not in XML_TRANSLATED_ATTRS:
        return
    if element.text:
        term = _clean_term(element.text.strip())
        if term:
            terms.add(term)
    is_component = (
        tag[:1].isupper()
        or "t-call" in element.attrib
        or "t-call-slot" in element.attrib
        or "t-component" in element.attrib
        or "t-set-slot" in element.attrib
    )
    for attr, value in element.attrib.items():
        if (not is_component and attr in OWL_TRANSLATED_ATTRS) or (
            is_component and attr.endswith(".translate")
        ):
            term = _clean_term(value.strip())
            if term:
                terms.add(term)
    for child in element:
        _qweb_terms_from_element(child, terms)
        if child.tail:
            term = _clean_term(child.tail.strip())
            if term:
                terms.add(term)


def extract_qweb_terms(path: Path) -> set[str]:
    """Return text and translated-attribute terms from a QWeb XML template."""
    terms: set[str] = set()
    try:
        tree = ET.parse(path)
    except (ET.ParseError, OSError, UnicodeDecodeError):
        return terms
    _qweb_terms_from_element(tree.getroot(), terms)
    return terms


def extract_view_xml_terms(path: Path) -> set[str]:
    """Return translated attributes and element text terms from data/view XML."""
    terms: set[str] = set()
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return terms
    for match in ATTR_RE.finditer(text):
        term = _clean_attr_term(match.group(2))
        if term:
            terms.add(term)
    try:
        tree = ET.parse(path)
    except (ET.ParseError, OSError):
        return terms
    _xml_text_terms(tree.getroot(), terms)
    return terms


def _is_technical_xml_term(term: str) -> bool:
    if term.startswith(("<", "{", "[")):
        return False
    if "." in term and " " not in term:
        return True
    return False


def _xml_text_terms(element: ET.Element, terms: set[str]) -> None:
    """Collect element text of data/view XML (records, stat buttons, headings)."""
    for child in element:
        if child.text:
            raw = child.text
            if raw.strip() and not raw.strip().startswith("\n"):
                term = _clean_term(raw.strip())
                if term and not _is_technical_xml_term(term):
                    terms.add(term)
        if child.tail:
            raw = child.tail
            if raw.strip() and not raw.strip().startswith("\n"):
                term = _clean_term(raw.strip())
                if term and not _is_technical_xml_term(term):
                    terms.add(term)
        _xml_text_terms(child, terms)


def _manifest_terms(module_dir: Path) -> set[str]:
    terms: set[str] = set()
    manifest = module_dir / "__manifest__.py"
    if manifest.is_file():
        try:
            data = ast.literal_eval(manifest.read_text(encoding="utf-8"))
        except (ValueError, SyntaxError, OSError):
            data = {}
        if isinstance(data, dict):
            for key in ("name", "summary"):
                value = data.get(key)
                if isinstance(value, str):
                    term = _clean_term(value.strip())
                    if term:
                        terms.add(term)
    readme = module_dir / "README.md"
    if readme.is_file():
        try:
            content = readme.read_text(encoding="utf-8").strip()
        except (OSError, UnicodeDecodeError):
            content = ""
        if content:
            terms.add(content)
    return terms


def extract_module_terms(module_dir: Path) -> set[str]:
    """Return the distinct translatable msgids of one module from its sources."""
    module_dir = Path(module_dir)
    terms: set[str] = _manifest_terms(module_dir)
    for path in sorted(module_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(module_dir)
        if any(part.startswith(".") for part in rel.parts):
            continue
        if "tests" in rel.parts:
            continue
        suffix = path.suffix
        if suffix == ".py":
            terms |= extract_python_terms(path)
        elif suffix == ".js":
            terms |= extract_javascript_terms(path)
        elif suffix == ".xml":
            rel_text = rel.as_posix()
            if "static/src" in rel_text:
                terms |= extract_qweb_terms(path)
            else:
                terms |= extract_view_xml_terms(path)
    return terms

# ---------------------------------------------------------------------------
# PO parsing (standard library only)
# ---------------------------------------------------------------------------

UNESCAPE = {
    "n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\",
}


def _po_unquote(raw: str) -> str:
    raw = raw.strip()
    if len(raw) < 2 or raw[0] != '"' or raw[-1] != '"':
        raise ValueError(f"not a quoted string: {raw!r}")
    body = raw[1:-1]
    out = []
    index = 0
    while index < len(body):
        ch = body[index]
        if ch == "\\" and index + 1 < len(body):
            nxt = body[index + 1]
            out.append(UNESCAPE.get(nxt, nxt))
            index += 2
        else:
            out.append(ch)
            index += 1
    return "".join(out)


@dataclass
class PoEntry:
    msgctxt: str | None = None
    msgid: str = ""
    msgid_plural: str | None = None
    msgstr: str = ""
    msgstr_plural: dict[int, str] = field(default_factory=dict)
    flags: set[str] = field(default_factory=set)
    occurrences: list[str] = field(default_factory=list)
    comments: list[str] = field(default_factory=list)
    lineno: int = 0

    @property
    def is_header(self) -> bool:
        return self.msgid == "" and self.msgctxt is None and not self.msgid_plural

    @property
    def fuzzy(self) -> bool:
        return "fuzzy" in self.flags


@dataclass
class PoFile:
    entries: list[PoEntry] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def parse_po(text: str) -> PoFile:
    """Parse PO text into entries; collect syntax errors as line-numbered messages."""
    pofile = PoFile()
    state: dict[str, object] = {"current": None, "mode": None, "plural_index": None}

    def finish() -> None:
        if state["current"] is not None:
            pofile.entries.append(state["current"])
        state["current"] = None
        state["mode"] = None
        state["plural_index"] = None

    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line:
            finish()
            continue
        if line.startswith("#~"):
            continue
        if line.startswith("#"):
            entry = state["current"]
            if entry is None:
                entry = PoEntry(lineno=lineno)
                state["current"] = entry
            if line.startswith("#,"):
                entry.flags.update(f.strip() for f in line[2:].split(",") if f.strip())
            elif line.startswith("#:"):
                entry.occurrences.extend(line[2:].split())
            elif line.startswith("#."):
                entry.comments.append(line[2:].strip())
            elif line.startswith("#|"):
                pass
            else:
                entry.comments.append(line[1:].strip())
            continue
        if line.startswith('"'):
            current = state["current"]
            if current is None:
                pofile.errors.append(f"line {lineno}: continuation string without msgid")
                continue
            try:
                value = _po_unquote(line)
            except ValueError as exc:
                pofile.errors.append(f"line {lineno}: {exc}")
                continue
            mode = state["mode"]
            if mode == "msgctxt":
                current.msgctxt = (current.msgctxt or "") + value
            elif mode == "msgid":
                current.msgid += value
            elif mode == "msgid_plural":
                current.msgid_plural = (current.msgid_plural or "") + value
            elif mode == "msgstr":
                current.msgstr += value
            elif mode == "msgstr_plural" and state["plural_index"] is not None:
                current.msgstr_plural[state["plural_index"]] += value
            else:
                pofile.errors.append(f"line {lineno}: continuation string without msgstr")
            continue
        if line.startswith("msgctxt "):
            if state["current"] is None:
                state["current"] = PoEntry(lineno=lineno)
            state["mode"] = "msgctxt"
            try:
                value = _po_unquote(line[len("msgctxt "):])
            except ValueError as exc:
                pofile.errors.append(f"line {lineno}: {exc}")
                value = ""
            state["current"].msgctxt = value
        elif line.startswith("msgid_plural "):
            if state["current"] is None:
                state["current"] = PoEntry(lineno=lineno)
            state["mode"] = "msgid_plural"
            try:
                value = _po_unquote(line[len("msgid_plural "):])
            except ValueError as exc:
                pofile.errors.append(f"line {lineno}: {exc}")
                value = ""
            state["current"].msgid_plural = value
        elif line.startswith("msgid "):
            current = state["current"]
            if current is not None and (current.msgid or current.msgstr or current.msgstr_plural):
                finish()
            if state["current"] is None:
                state["current"] = PoEntry(lineno=lineno)
            state["mode"] = "msgid"
            try:
                value = _po_unquote(line[len("msgid "):])
            except ValueError as exc:
                pofile.errors.append(f"line {lineno}: {exc}")
                value = ""
            state["current"].msgid = value
        elif line.startswith("msgstr["):
            match = re.match(r"msgstr\[(\d+)\] (.*)$", line)
            if not match or state["current"] is None:
                pofile.errors.append(f"line {lineno}: malformed msgstr plural line: {line!r}")
                continue
            state["mode"] = "msgstr_plural"
            state["plural_index"] = int(match.group(1))
            try:
                value = _po_unquote(match.group(2))
            except ValueError as exc:
                pofile.errors.append(f"line {lineno}: {exc}")
                value = ""
            state["current"].msgstr_plural[state["plural_index"]] = value
        elif line.startswith("msgstr "):
            current = state["current"]
            if current is None:
                pofile.errors.append(f"line {lineno}: msgstr without msgid")
                continue
            state["mode"] = "msgstr"
            try:
                value = _po_unquote(line[len("msgstr "):])
            except ValueError as exc:
                pofile.errors.append(f"line {lineno}: {exc}")
                value = ""
            current.msgstr = value
        else:
            pofile.errors.append(f"line {lineno}: unrecognized PO line: {line!r}")
    finish()
    return pofile

# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

PRINTF_RE = re.compile(
    r"%%|%(?:\((?P<name>[^)]+)\))?[-+#0]?(?:\d+|\*)?(?:\.(?:\d+|\*))?[hlL]?[diouxXeEfFgGcrsa]"
)
BRACE_RE = re.compile(r"\{\{[^{}]*\}\}|#\{[^{}]*\}|\{[A-Za-z_][A-Za-z0-9_.]*\}")
TAG_TOKEN_RE = re.compile(r"<\s*(/?)\s*([A-Za-z][A-Za-z0-9:_-]*)([^<>]*?)(/?)\s*>")


def parse_header(entry: PoEntry) -> dict[str, str]:
    fields: dict[str, str] = {}
    for line in entry.msgstr.splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            fields[key.strip()] = value.strip()
    return fields


def _printf_tokens(text: str) -> Counter:
    counter: Counter = Counter()
    for match in PRINTF_RE.finditer(text):
        token = match.group(0)
        if token.startswith("%("):
            counter[token.split(")", 1)[0] + ")"] += 1
        else:
            counter[token[-1] if token != "%%" else "%%"] += 1
    return counter


def _brace_tokens(text: str) -> Counter:
    return Counter(BRACE_RE.findall(text))


def _tag_tokens(text: str) -> Counter:
    tokens: Counter = Counter()
    for match in TAG_TOKEN_RE.finditer(text):
        closing, name, _attrs, selfclose = match.groups()
        if closing:
            tokens[f"close:{name.lower()}"] += 1
        elif selfclose:
            tokens[f"self:{name.lower()}"] += 1
        else:
            tokens[f"open:{name.lower()}"] += 1
    return tokens


def _format_problems(msgid: str, msgstr: str) -> list[str]:
    problems: list[str] = []
    id_printf, str_printf = _printf_tokens(msgid), _printf_tokens(msgstr)
    if id_printf != str_printf:
        problems.append(
            f"placeholder mismatch: msgid {dict(id_printf)} vs msgstr {dict(str_printf)}"
        )
    id_braces, str_braces = _brace_tokens(msgid), _brace_tokens(msgstr)
    if id_braces != str_braces:
        problems.append(
            f"brace placeholder mismatch: msgid {dict(id_braces)} vs msgstr {dict(str_braces)}"
        )
    id_tags, str_tags = _tag_tokens(msgid), _tag_tokens(msgstr)
    if id_tags != str_tags:
        problems.append(f"tag mismatch: msgid {dict(id_tags)} vs msgstr {dict(str_tags)}")
    if msgid.startswith("\n") != msgstr.startswith("\n"):
        problems.append("leading newline mismatch")
    if msgid.endswith("\n") != msgstr.endswith("\n"):
        problems.append("trailing newline mismatch")
    return problems


def validate_po_text(text: str) -> list[str]:
    """Return a list of human-readable validation problems (empty when valid)."""
    problems: list[str] = []
    pofile = parse_po(text)
    problems.extend(pofile.errors)
    if not pofile.entries:
        return problems + ["no PO entries found"]
    header = pofile.entries[0]
    if not header.is_header:
        problems.append("first entry is not the header (empty msgid)")
    else:
        fields = parse_header(header)
        if fields.get("Language") not in ("tr", "tr_TR"):
            problems.append(f"header Language must be tr, got {fields.get('Language')!r}")
        content_type = fields.get("Content-Type", "")
        if "charset=UTF-8" not in content_type.replace(" ", ""):
            problems.append(f"header Content-Type must declare charset=UTF-8, got {content_type!r}")
        plural = fields.get("Plural-Forms", "")
        match = re.search(r"nplurals\s*=\s*(\d+)", plural)
        if not match:
            problems.append(f"header is missing Plural-Forms nplurals, got {plural!r}")
        elif match.group(1) != "2":
            problems.append(f"Turkish Plural-Forms must be nplurals=2, got {plural!r}")
        if "plural=" not in plural:
            problems.append(f"header Plural-Forms is missing plural=, got {plural!r}")
    seen: dict[tuple[str | None, str, str | None], int] = {}
    for entry in pofile.entries:
        if entry.is_header:
            continue
        where = f"line {entry.lineno} ({entry.msgid[:40]!r})"
        key = (entry.msgctxt, entry.msgid, entry.msgid_plural)
        if key in seen:
            problems.append(f"{where}: duplicate entry also at line {seen[key]}")
        else:
            seen[key] = entry.lineno
        if entry.fuzzy:
            problems.append(f"{where}: fuzzy entry")
        if entry.msgid_plural is None:
            if not entry.msgstr.strip():
                problems.append(f"{where}: untranslated entry (empty msgstr)")
                continue
            if entry.msgstr_plural:
                problems.append(f"{where}: plural msgstr on a singular entry")
            for problem in _format_problems(entry.msgid, entry.msgstr):
                problems.append(f"{where}: {problem}")
        else:
            if entry.msgstr:
                problems.append(f"{where}: singular msgstr on a plural entry")
            expected = {0, 1}
            if set(entry.msgstr_plural) != expected:
                indices = sorted(entry.msgstr_plural)
                problems.append(f"{where}: plural msgstr indices must be 0 and 1, got {indices}")
            for index in sorted(expected):
                value = entry.msgstr_plural.get(index, "")
                if not value.strip():
                    problems.append(f"{where}: untranslated plural form msgstr[{index}]")
            if 0 in entry.msgstr_plural:
                for problem in _format_problems(entry.msgid, entry.msgstr_plural[0]):
                    problems.append(f"{where}: msgstr[0] {problem}")
            if 1 in entry.msgstr_plural:
                for problem in _format_problems(entry.msgid_plural, entry.msgstr_plural[1]):
                    problems.append(f"{where}: msgstr[1] {problem}")
    return problems


def validate_po_file(path: Path) -> list[str]:
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return [f"{path}: cannot read file: {exc}"]
    return [f"{path}: {problem}" for problem in validate_po_text(text)]

# ---------------------------------------------------------------------------
# Inventory
# ---------------------------------------------------------------------------


def _tier_for(module: str) -> str:
    if module in EXCLUDED_EXACT or module.startswith(EXCLUDED_PREFIXES):
        return "excluded"
    if module in T0_MODULES:
        return "T0"
    if module in T2_MODULES or module.startswith("test_"):
        return "T2"
    return "T1"


def _module_dirs(root: Path, source: str) -> list[Path]:
    base = root / source
    if not base.is_dir():
        return []
    return sorted(
        path for path in base.iterdir()
        if path.is_dir() and not path.name.startswith(".") and (path / "__manifest__.py").is_file()
    )


@dataclass
class InventoryRow:
    module: str
    source: str
    has_po: bool
    terms: int
    tier: str

    def as_dict(self) -> dict[str, object]:
        return {
            "module": self.module,
            "source": self.source,
            "has_tr_po": self.has_po,
            "terms": self.terms,
            "tier": self.tier,
        }


def build_inventory(root: Path) -> list[InventoryRow]:
    """Return the Turkish translation gap inventory for addons/ and oca/."""
    rows: list[InventoryRow] = []
    for source in ("addons", "oca"):
        for module_dir in _module_dirs(root, source):
            has_po = (module_dir / "i18n" / "tr.po").is_file()
            terms = len(extract_module_terms(module_dir))
            rows.append(InventoryRow(
                module=module_dir.name,
                source=source,
                has_po=has_po,
                terms=terms,
                tier=_tier_for(module_dir.name),
            ))
    return rows

# ---------------------------------------------------------------------------
# Coverage
# ---------------------------------------------------------------------------


def resolve_module_dir(root: Path, value: str) -> Path:
    candidate = Path(value)
    if candidate.is_dir() and (candidate / "__manifest__.py").is_file():
        return candidate
    direct = root / value
    if direct.is_dir():
        return direct
    for source in ("addons", "oca", "upstream"):
        candidate = root / source / value
        if candidate.is_dir():
            return candidate
    raise SystemExit(f"module not found: {value}")


def pot_terms(pot_path: Path) -> set[str]:
    """Return the msgids of an Odoo i18n export POT file."""
    pofile = parse_po(pot_path.read_text(encoding="utf-8"))
    return {entry.msgid for entry in pofile.entries if not entry.is_header}


def coverage(
    root: Path, module_dir: Path, po_path: Path, pot: Path | None = None
) -> tuple[list[str], list[str], int]:
    """Return (missing msgids, extra msgids, translated count) for a module tr.po."""
    terms = pot_terms(pot) if pot else extract_module_terms(module_dir)
    pofile = parse_po(po_path.read_text(encoding="utf-8"))
    po_msgids = {
        entry.msgid for entry in pofile.entries
        if not entry.is_header and entry.msgstr.strip()
    }
    missing = sorted(terms - po_msgids)
    extra = sorted(po_msgids - terms)
    return missing, extra, len(po_msgids & terms)

# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _print_inventory(rows: list[InventoryRow], fmt: str, show_all: bool) -> None:
    missing = [row for row in rows if not row.has_po]
    present = [row for row in rows if row.has_po]
    if fmt == "json":
        payload = {
            "summary": {
                "total": len(rows),
                "missing": len(missing),
                "present": len(present),
                "missing_terms": sum(row.terms for row in missing),
                "present_terms": sum(row.terms for row in present),
            },
            "rows": [row.as_dict() for row in rows],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    if fmt == "csv":
        writer = csv.DictWriter(
            sys.stdout, fieldnames=["module", "source", "has_tr_po", "terms", "tier"]
        )
        writer.writeheader()
        for row in rows:
            writer.writerow(row.as_dict())
        return
    print(f"{'module':48} {'source':7} {'tr.po':6} {'terms':>6} tier")
    for row in rows:
        if not show_all and row.has_po:
            continue
        have = "yes" if row.has_po else "NO"
        print(f"{row.module:48} {row.source:7} {have:6} {row.terms:6d} {row.tier}")
    print()
    by_tier: dict[str, list[InventoryRow]] = defaultdict(list)
    for row in missing:
        by_tier[row.tier].append(row)
    for tier in ("T0", "T1", "T2", "excluded"):
        group = by_tier.get(tier, [])
        if group:
            terms = sum(r.terms for r in group)
            print(f"{tier:9} missing modules: {len(group):3d}  terms: {terms:6d}")
    print(f"Total modules: {len(rows)} | with tr.po: {len(present)} | missing: {len(missing)} "
          f"| missing terms: {sum(row.terms for row in missing)}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m tools.i18n_tools",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    inventory = sub.add_parser("inventory", help="list modules missing i18n/tr.po with term counts")
    inventory.add_argument("--root", default=".", help="repository root (default: .)")
    inventory.add_argument("--format", choices=("table", "json", "csv"), default="table")
    inventory.add_argument("--tier", choices=("T0", "T1", "T2", "excluded"), help="only this tier")
    inventory.add_argument("--missing-only", action="store_true", help="only modules without tr.po")

    validate = sub.add_parser("validate", help="validate Turkish .po files")
    validate.add_argument("files", nargs="+", type=Path)

    cov = sub.add_parser("coverage", help="compare a module tr.po with its source terms")
    cov.add_argument("module", help="module name or path")
    cov.add_argument("po", type=Path)
    cov.add_argument("--root", default=".")
    cov.add_argument("--pot", type=Path, help="Odoo i18n export POT with the authoritative terms")

    extract = sub.add_parser("extract", help="print a module source terms")
    extract.add_argument("module", help="module name or path")
    extract.add_argument("--root", default=".")
    extract.add_argument("--pot", action="store_true", help="print a POT-like listing")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "inventory":
        root = Path(args.root).resolve()
        rows = build_inventory(root)
        if args.tier:
            rows = [row for row in rows if row.tier == args.tier]
        if args.missing_only:
            rows = [row for row in rows if not row.has_po]
        _print_inventory(rows, args.format, show_all=False)
        return 0
    if args.command == "validate":
        problems: list[str] = []
        for path in args.files:
            problems.extend(validate_po_file(path))
        for problem in problems:
            print(problem)
        if problems:
            print(f"FAILED: {len(problems)} problem(s) in {len(args.files)} file(s)")
            return 1
        print(f"OK: {len(args.files)} file(s) valid")
        return 0
    if args.command == "coverage":
        root = Path(args.root).resolve()
        module_dir = resolve_module_dir(root, args.module)
        missing, extra, translated = coverage(root, module_dir, args.po, args.pot)
        total = translated + len(missing)
        percent = 100.0 * translated / total if total else 100.0
        print(f"{module_dir.name}: translated {translated}/{total} ({percent:.1f}%)")
        for msgid in missing:
            print(f"MISSING: {msgid[:120]!r}")
        for msgid in extra:
            print(f"EXTRA: {msgid[:120]!r}")
        return 1 if missing or extra else 0
    if args.command == "extract":
        root = Path(args.root).resolve()
        module_dir = resolve_module_dir(root, args.module)
        terms = sorted(extract_module_terms(module_dir))
        if args.pot:
            print(f"# Extracted terms for {module_dir.name}")
            for term in terms:
                lines = term.splitlines() or [""]
                if len(lines) == 1 and len(term) < 70:
                    print(f'msgid "{_po_escape(term)}"')
                else:
                    print('msgid ""')
                    for line in lines[:-1]:
                        print(f'"{_po_escape(line)}\\n"')
                    print(f'"{_po_escape(lines[-1])}"')
                print('msgstr ""')
                print()
        else:
            for term in terms:
                print(term.replace("\n", "\\n"))
            print(f"# {len(terms)} terms", file=sys.stderr)
        return 0
    return 2


def _po_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


if __name__ == "__main__":
    sys.exit(main())
