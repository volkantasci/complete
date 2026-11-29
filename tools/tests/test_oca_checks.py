# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Checks of the modules ported from the OCA into oca/."""

from __future__ import annotations

import subprocess
from pathlib import Path

from tools.check_manifests import (
    check_manifests,
    check_oca_manifests,
    check_upstream_manifests,
)
from tools.check_manifests import main as manifests_main
from tools.check_sources import check_sources, check_upstream_sources
from tools.check_sources import main as sources_main
from tools.tests.test_checks import write

SHA = "0123456789abcdef0123456789abcdef01234567"
HEADER = (
    "# Sources\n\n"
    "| Module | OCA repository | Branch | Commit | Day | What changed |\n"
    "|---|---|---|---|---|---|\n"
)


def oca_manifest(**values) -> str:
    data = {
        "name": "X",
        "version": "20.0.1.0.0",
        "license": "AGPL-3",
        "author": "Someone, Odoo Community Association (OCA)",
        "installable": True,
    }
    data.update(values)
    data = {key: value for key, value in data.items() if value is not ...}
    return repr(data) + "\n"


def row(module, repo="OCA/server-ux", branch="20.0", commit=SHA) -> str:
    return f"| {module} | {repo} | {branch} | {commit} | 2026-11-25 | Nothing. |\n"


def git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


# Manifests


def test_oca_manifest_accepts_upstream_names_and_absent_installable(tmp_path):
    write(tmp_path / "oca/date_range/__manifest__.py", oca_manifest())
    write(tmp_path / "oca/report_xlsx/__manifest__.py", oca_manifest(installable=...))
    write(tmp_path / "oca/account_x/__manifest__.py", oca_manifest(license="LGPL-3"))
    write(tmp_path / "oca/SOURCES.md", HEADER)
    assert check_oca_manifests(tmp_path / "oca") == []


def test_oca_manifest_rules(tmp_path):
    bad = oca_manifest(
        version="19.0.1.0.0", license="OEEL-1", installable=False, author="Someone"
    )
    write(tmp_path / "oca/mod_bad/__manifest__.py", bad)
    problems = check_oca_manifests(tmp_path / "oca")
    assert len(problems) == 4
    assert all(p.startswith("oca/mod_bad: ") for p in problems)
    for word in ("version", "license", "installable", "author"):
        assert any(word in p for p in problems), word


def test_oca_manifest_author_missing_or_not_a_string(tmp_path):
    write(tmp_path / "oca/a/__manifest__.py", oca_manifest(author=...))
    write(tmp_path / "oca/b/__manifest__.py", oca_manifest(author=["Odoo Community Association"]))
    problems = check_oca_manifests(tmp_path / "oca")
    assert [p.split(":")[0] for p in problems] == ["oca/a", "oca/b"]
    assert all("Odoo Community Association" in p for p in problems)


def test_oca_manifest_not_a_literal_dict(tmp_path):
    write(tmp_path / "oca/broken/__manifest__.py", "dict(name='x')\n")
    write(tmp_path / "oca/listy/__manifest__.py", "['x']\n")
    problems = check_oca_manifests(tmp_path / "oca")
    assert problems[0].startswith("oca/broken: manifest is not a literal dict")
    assert problems[1] == "oca/listy: manifest is not a dict"


def test_oca_skips_files_dot_dirs_and_dirs_without_manifest(tmp_path):
    write(tmp_path / "oca/SOURCES.md", HEADER)
    write(tmp_path / "oca/.hidden/__manifest__.py", oca_manifest(version="1.0"))
    write(tmp_path / "oca/notes/readme.txt", "x\n")
    assert check_oca_manifests(tmp_path / "oca") == []
    assert check_oca_manifests(tmp_path / "missing") == []


def test_oca_ignores_untracked_manifest(tmp_path):
    git(tmp_path, "init", "-q")
    write(tmp_path / "oca/tracked/__manifest__.py", oca_manifest(version="19.0.1.0.0"))
    git(tmp_path, "add", "oca/tracked/__manifest__.py")
    write(tmp_path / "oca/draft/__manifest__.py", oca_manifest(version="19.0.1.0.0"))
    problems = check_oca_manifests(tmp_path / "oca")
    assert problems == [
        "oca/tracked: version must start with 20.0. (20.0 + upstream's last three numbers)"
    ]


def test_addons_rules_are_unchanged_by_oca(tmp_path):
    # An OCA-style name in addons/ is still refused there.
    write(tmp_path / "addons/date_range/__manifest__.py", oca_manifest())
    assert check_manifests(tmp_path / "addons") == [
        "date_range: module name must match ^complete_[a-z0-9_]+$"
    ]


def test_manifests_main_checks_addons_and_oca(tmp_path, monkeypatch, capsys):
    write(tmp_path / "oca/mod/__manifest__.py", oca_manifest(license="MIT"))
    monkeypatch.chdir(tmp_path)
    assert manifests_main() == 1
    assert "oca/mod: license must be one of" in capsys.readouterr().out


# Sources


def test_sources_pass(tmp_path):
    write(tmp_path / "oca/a/__manifest__.py", oca_manifest())
    write(tmp_path / "oca/b/__manifest__.py", oca_manifest())
    write(tmp_path / "oca/SOURCES.md", HEADER + row("a") + row("b", branch="19.0"))
    assert check_sources(tmp_path / "oca") == []


def test_sources_no_oca_directory_or_no_modules(tmp_path):
    assert check_sources(tmp_path / "oca") == []
    (tmp_path / "oca").mkdir()
    assert check_sources(tmp_path / "oca") == []


def test_sources_file_missing(tmp_path):
    write(tmp_path / "oca/a/__manifest__.py", oca_manifest())
    [problem] = check_sources(tmp_path / "oca")
    assert problem.startswith("oca/SOURCES.md is missing: add it")


def test_sources_missing_duplicate_and_orphan_rows(tmp_path):
    write(tmp_path / "oca/a/__manifest__.py", oca_manifest())
    write(tmp_path / "oca/b/__manifest__.py", oca_manifest())
    write(tmp_path / "oca/SOURCES.md", HEADER + row("a") + row("a") + row("gone"))
    problems = check_sources(tmp_path / "oca")
    assert len(problems) == 3
    assert "oca/SOURCES.md:6: a already has a row on line 5" in problems[0]
    assert problems[1].startswith("oca/SOURCES.md:7: gone has a row but there is no oca/gone/")
    assert "remove the row or add the module" in problems[1]
    assert problems[2].startswith("oca/b: no row in oca/SOURCES.md; add | module |")


def test_sources_bad_cells(tmp_path):
    for name in ("a", "b", "c", "d"):
        write(tmp_path / f"oca/{name}/__manifest__.py", oca_manifest())
    text = (
        HEADER
        + row("a", repo="server-ux")
        + row("b", branch="main")
        + row("c", commit=SHA[:12])
        + "| d | OCA/x |\n"
    )
    write(tmp_path / "oca/SOURCES.md", text)
    problems = check_sources(tmp_path / "oca")
    assert "a: repository must be OCA/<repo>, got 'server-ux'" in problems[0]
    assert "b: branch must be the upstream branch" in problems[1]
    assert "c: commit must be the full 40-character" in problems[2]
    assert problems[3].startswith("oca/SOURCES.md:8: a row needs at least module")
    assert problems[4].startswith("oca/d: no row")
    assert len(problems) == 5


def test_sources_uppercase_commit_is_refused(tmp_path):
    write(tmp_path / "oca/a/__manifest__.py", oca_manifest())
    write(tmp_path / "oca/SOURCES.md", HEADER + row("a", commit=SHA.upper()))
    assert len(check_sources(tmp_path / "oca")) == 1


def test_sources_commit_with_module_and_row_passes(tmp_path):
    git(tmp_path, "init", "-q")
    write(tmp_path / "oca/a/__manifest__.py", oca_manifest())
    write(tmp_path / "oca/SOURCES.md", HEADER + row("a"))
    git(tmp_path, "add", "oca/a", "oca/SOURCES.md")
    assert check_sources(tmp_path / "oca") == []


def test_sources_module_committed_without_row_fails(tmp_path):
    git(tmp_path, "init", "-q")
    write(tmp_path / "oca/a/__manifest__.py", oca_manifest())
    write(tmp_path / "oca/SOURCES.md", HEADER)
    git(tmp_path, "add", "oca/a", "oca/SOURCES.md")
    assert check_sources(tmp_path / "oca") == [
        "oca/a: no row in oca/SOURCES.md; add | module | OCA/<repo> | branch | "
        "full 40-character commit | day | what changed |"
    ]


def test_sources_untracked_module_needs_no_row_but_may_have_one(tmp_path):
    # Another implementer's module that is not staged yet: no row needed, and a row
    # for it (already in the shared SOURCES.md) is accepted while the module exists.
    git(tmp_path, "init", "-q")
    write(tmp_path / "oca/a/__manifest__.py", oca_manifest())
    write(tmp_path / "oca/draft/__manifest__.py", oca_manifest())
    write(tmp_path / "oca/wip/__manifest__.py", oca_manifest())
    write(tmp_path / "oca/SOURCES.md", HEADER + row("a") + row("wip"))
    git(tmp_path, "add", "oca/a", "oca/SOURCES.md")
    assert check_sources(tmp_path / "oca") == []


def test_sources_main_reports_and_fails(tmp_path, monkeypatch, capsys):
    write(tmp_path / "oca/a/__manifest__.py", oca_manifest())
    write(tmp_path / "oca/SOURCES.md", HEADER)
    monkeypatch.chdir(tmp_path)
    assert sources_main() == 1
    assert "oca/a: no row in oca/SOURCES.md" in capsys.readouterr().out


def test_upstream_manifests_and_sources(tmp_path):
    write(
        tmp_path / "upstream/l10n_tr_nilvera/__manifest__.py",
        oca_manifest(license="LGPL-3", author="Odoo S.A.", installable=...),
    )
    write(
        tmp_path / "upstream/bad_mod/__manifest__.py",
        oca_manifest(version="19.0.1.0.0", license="OEEL-1", author=""),
    )
    problems = check_upstream_manifests(tmp_path / "upstream")
    assert not any("l10n_tr_nilvera" in p for p in problems)
    assert len([p for p in problems if p.startswith("upstream/bad_mod:")]) == 3

    up_header = (
        "# Upstream Sources\n\n"
        "| Module | Upstream repository | Branch | Commit | Day | What changed |\n"
        "|---|---|---|---|---|---|\n"
    )
    write(
        tmp_path / "upstream/SOURCES.md",
        up_header
        + f"| l10n_tr_nilvera | odoo/odoo | master | {SHA} | 2026-11-29 | Ported. |\n"
        + f"| bad_mod | invalidrepo | badbranch | {SHA[:10]} | 2026-11-29 | Bad. |\n",
    )
    src_problems = check_upstream_sources(tmp_path / "upstream")
    assert not any("l10n_tr_nilvera" in p for p in src_problems)
    assert len(src_problems) == 3
