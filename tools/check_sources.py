# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Check that oca/SOURCES.md lists every module under oca/ exactly once.

A row is a Markdown table line:

    | module | OCA/<repo> | branch | 40-character commit | day | what changed |

Which modules must have a row: those whose ``__manifest__.py`` git knows (tracked or
staged), so a module committed without its row fails, while another implementer's
untracked draft does not. Which rows are allowed: rows for a module that git knows or
that is present in the working tree, so a commit that stages a module together with
its row passes, and so does a shared SOURCES.md that already holds the row of a module
still being written. A clean checkout (CI) has only committed modules, so there a row
without its module fails.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from tools.check_manifests import oca_module_dirs

SOURCES = "SOURCES.md"
ROW_FORMAT = "| module | OCA/<repo> | branch | full 40-character commit | day | what changed |"
REPO_RE = re.compile(r"^OCA/[A-Za-z0-9._-]+$")
BRANCH_RE = re.compile(r"^[0-9]+\.[0-9]+$")
COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")
HEADER_FIRST_CELL = "module"


def _cells(line: str) -> list[str] | None:
    """Return the cells of a table row, or ``None`` when the line is not a row."""
    line = line.strip()
    if not line.startswith("|"):
        return None
    cells = [cell.strip() for cell in line.strip("|").split("|")]
    if all(re.fullmatch(r":?-+:?", cell) for cell in cells if cell):
        return None  # the separator line under the header
    if cells and cells[0].lower() == HEADER_FIRST_CELL:
        return None
    return cells


def parse_sources(text: str) -> list[tuple[int, list[str]]]:
    """Return ``(line number, cells)`` for every data row of the table."""
    rows = []
    for number, line in enumerate(text.splitlines(), start=1):
        cells = _cells(line)
        if cells is not None:
            rows.append((number, cells))
    return rows


def check_sources(oca: Path) -> list[str]:
    oca = Path(oca)
    required = {path.name for path in oca_module_dirs(oca)}
    present = required | {path.name for path in oca_module_dirs(oca, include_untracked=True)}
    sources = oca / SOURCES
    where = f"oca/{SOURCES}"
    if not sources.is_file():
        if required:
            return [f"{where} is missing: add it with one row per module, {ROW_FORMAT}"]
        return []

    problems = []
    seen: dict[str, int] = {}
    for number, cells in parse_sources(sources.read_text(encoding="utf-8")):
        at = f"{where}:{number}"
        if len(cells) < 4 or not cells[0]:
            problems.append(f"{at}: a row needs at least module, repository, branch and "
                            f"commit cells: {ROW_FORMAT}")
            continue
        module, repo, branch, commit = cells[:4]
        if module in seen:
            problems.append(f"{at}: {module} already has a row on line {seen[module]}; "
                            "keep exactly one row per module")
            continue
        seen[module] = number
        if module not in present:
            problems.append(f"{at}: {module} has a row but there is no oca/{module}/ "
                            "with a __manifest__.py; remove the row or add the module")
        if not REPO_RE.match(repo):
            problems.append(f"{at}: {module}: repository must be OCA/<repo>, got {repo!r}")
        if not BRANCH_RE.match(branch):
            problems.append(f"{at}: {module}: branch must be the upstream branch such as "
                            f"19.0 or 20.0, got {branch!r}")
        if not COMMIT_RE.match(commit):
            problems.append(f"{at}: {module}: commit must be the full 40-character "
                            f"lowercase hex hash of the upstream commit, got {commit!r}")
    for module in sorted(required - seen.keys()):
        problems.append(f"oca/{module}: no row in {where}; add {ROW_FORMAT}")
    return problems


UPSTREAM_ROW_FORMAT = (
    "| module | <org>/<repo> | branch | full 40-character commit | day | what changed |"
)
UPSTREAM_REPO_RE = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")
UPSTREAM_BRANCH_RE = re.compile(r"^([0-9]+\.[0-9]+|saas-[0-9]+\.[0-9]+|master|main)$")


def check_upstream_sources(upstream: Path) -> list[str]:
    upstream = Path(upstream)
    required = {path.name for path in oca_module_dirs(upstream)}
    present = required | {path.name for path in oca_module_dirs(upstream, include_untracked=True)}
    sources = upstream / SOURCES
    where = f"upstream/{SOURCES}"
    if not sources.is_file():
        if required:
            return [
                f"{where} is missing: add it with one row per module, {UPSTREAM_ROW_FORMAT}"
            ]
        return []

    problems = []
    seen: dict[str, int] = {}
    for number, cells in parse_sources(sources.read_text(encoding="utf-8")):
        at = f"{where}:{number}"
        if len(cells) < 4 or not cells[0]:
            problems.append(
                f"{at}: a row needs at least module, repository, branch and "
                f"commit cells: {UPSTREAM_ROW_FORMAT}"
            )
            continue
        module, repo, branch, commit = cells[:4]
        if module in seen:
            problems.append(
                f"{at}: {module} already has a row on line {seen[module]}; "
                "keep exactly one row per module"
            )
            continue
        seen[module] = number
        if module not in present:
            problems.append(
                f"{at}: {module} has a row but there is no upstream/{module}/ "
                "with a __manifest__.py; remove the row or add the module"
            )
        if not UPSTREAM_REPO_RE.match(repo):
            problems.append(f"{at}: {module}: repository must be <org>/<repo>, got {repo!r}")
        if not UPSTREAM_BRANCH_RE.match(branch):
            problems.append(
                f"{at}: {module}: branch must be an upstream branch such as "
                f"19.0, 20.0, saas-19.4, or master, got {branch!r}"
            )
        if not COMMIT_RE.match(commit):
            problems.append(
                f"{at}: {module}: commit must be the full 40-character "
                f"lowercase hex hash of the upstream commit, got {commit!r}"
            )
    for module in sorted(required - seen.keys()):
        problems.append(f"upstream/{module}: no row in {where}; add {UPSTREAM_ROW_FORMAT}")
    return problems


def main() -> int:
    problems = check_sources(Path.cwd() / "oca") + check_upstream_sources(Path.cwd() / "upstream")
    for problem in problems:
        print(problem)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
