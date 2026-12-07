# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
WORKFLOW = REPO / ".github" / "workflows" / "ci.yml"
VERSIONS = REPO / "docker" / "versions.env"


def _pinned_lines():
    return [
        line
        for line in VERSIONS.read_text().splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]


def _defined_names():
    return {line.split("=", 1)[0] for line in _pinned_lines()}


def _loader_pattern():
    text = WORKFLOW.read_text()
    match = re.search(r"grep -E '([^']+)' docker/versions\.env", text)
    assert match, "no grep -E '<pattern>' docker/versions.env command in ci.yml"
    return match.group(1)


def test_ci_loads_every_pinned_version():
    pattern = _loader_pattern()
    lines = _pinned_lines()
    for line in lines:
        assert re.search(pattern, line), f"pattern {pattern!r} misses {line!r}"
    loaded = {line.split("=", 1)[0] for line in lines if re.search(pattern, line)}
    assert loaded == _defined_names()


def test_ci_build_args_are_pinned():
    references = set(
        re.findall(r"\$\{\{\s*env\.([A-Za-z_][A-Za-z0-9_]*)\s*\}\}", WORKFLOW.read_text())
    )
    assert references, "ci.yml references no ${{ env.NAME }} variables"
    assert references <= _defined_names(), references - _defined_names()


SUMMARY_LINE = (
    "2026-11-08 17:16:47,781 1 INFO ci_modules odoo.tests.result: "
    "{} failed, {} error(s) of {} tests when loading database 'ci_modules'"
)
TEST_LOGGER = "2026-11-08 17:15:50,133 1 ERROR ci_modules odoo.addons.mod.tests.test_mod"


def _module_test_pattern(kind):
    text = WORKFLOW.read_text()
    match = re.search(rf"{kind} '([^']+)' odoo-test\.log", text)
    assert match, f"no {kind} '<pattern>' odoo-test.log check in ci.yml"
    return match.group(1)


def test_ci_failure_check_matches_the_test_runner_markers():
    pattern = _module_test_pattern(r"if grep -E")
    assert re.search(pattern, f"{TEST_LOGGER}: FAIL: TestMod.test_one")
    assert re.search(pattern, f"{TEST_LOGGER}: ERROR: TestMod.test_one")


def test_ci_failure_check_ignores_database_messages_odoo_handles():
    # A read-only request that writes is retried with a read/write cursor; the
    # database message logged on the way is not a test failure.
    pattern = _module_test_pattern(r"if grep -E")
    assert not re.search(pattern, "ERROR: cannot execute INSERT in a read-only transaction")
    assert not re.search(pattern, SUMMARY_LINE.format(0, 0, 108))


def test_ci_checks_job_runs_the_sources_check():
    assert "- run: python -m tools.check_sources\n" in WORKFLOW.read_text()


def test_ci_odoo_job_lists_the_modules_of_addons_and_oca(tmp_path):
    # Run the job's module-list lines on a small tree: addons/ directories, oca/
    # and upstream/ directories with a manifest count; SOURCES.md and dot dirs do not.
    text = WORKFLOW.read_text()
    lines = [
        line.strip()
        for line in text.splitlines()
        if re.match(r"\s*(addons|oca|upstream|modules)=\$\(", line)
    ]
    assert len(lines) == 4, lines
    for path in (
        "addons/.git",
        "addons/complete_a",
        "oca/date_range",
        "oca/notes",
        "oca/.x",
        "upstream/l10n_tr_nilvera",
        "upstream/.y",
    ):
        (tmp_path / path).mkdir(parents=True)
    (tmp_path / "oca/date_range/__manifest__.py").write_text("{}\n")
    (tmp_path / "oca/.x/__manifest__.py").write_text("{}\n")
    (tmp_path / "oca/SOURCES.md").write_text("x\n")
    (tmp_path / "upstream/l10n_tr_nilvera/__manifest__.py").write_text("{}\n")
    (tmp_path / "upstream/.y/__manifest__.py").write_text("{}\n")
    (tmp_path / "upstream/SOURCES.md").write_text("x\n")
    script = "\n".join([*lines, 'echo "$modules"'])
    result = subprocess.run(
        ["bash", "-eo", "pipefail", "-c", script],
        cwd=tmp_path, capture_output=True, text=True, check=True,
    )
    assert result.stdout.strip() == "complete_a,date_range,l10n_tr_nilvera"


def test_ci_requires_a_passing_test_summary():
    pattern = _module_test_pattern(r"if ! grep -qE")
    assert re.search(pattern, SUMMARY_LINE.format(0, 0, 108))
    assert not re.search(pattern, SUMMARY_LINE.format(0, 0, 0))
    assert not re.search(pattern, SUMMARY_LINE.format(1, 0, 108))
    assert not re.search(pattern, SUMMARY_LINE.format(0, 2, 108))


def test_ci_matrix_shards_partition_every_module_without_overlap():
    text = WORKFLOW.read_text()
    shard_specs = re.findall(r"test_modules:\s*([A-Za-z0-9_,]+)", text)
    assert "rest" in shard_specs
    dedicated_from_matrix = [
        mod
        for spec in shard_specs
        if spec != "rest"
        for mod in spec.split(",")
    ]
    # No duplicate modules across matrix shards.
    assert len(dedicated_from_matrix) == len(set(dedicated_from_matrix))
    # The bash 'dedicated=' exclusion list matches the dedicated matrix shards exactly.
    match = re.search(r'dedicated="([^"]+)"', text)
    assert match, "no dedicated=... list in ci.yml"
    dedicated_in_script = match.group(1).split(",")
    assert set(dedicated_in_script) == set(dedicated_from_matrix)
    assert len(dedicated_in_script) == len(dedicated_from_matrix)
    # Every dedicated module actually exists in the repository.
    addons = {
        p.name
        for p in (REPO / "addons").iterdir()
        if p.is_dir() and not p.name.startswith(".")
    }
    assert set(dedicated_from_matrix) <= addons


def test_ci_skips_odoo_only_for_documentation_changes():
    text = WORKFLOW.read_text()
    assert "needs: checks\n" in text
    assert "if: needs.checks.outputs.run_odoo == 'true'\n" in text
    match = re.search(r"grep -qvE '([^']+)' <<< \"\$changed\"", text)
    assert match, "no docs-only grep -qvE '<pattern>' filter in ci.yml"
    pattern = match.group(1)
    for docs_path in (
        "README.md",
        "docs/roadmap.md",
        "docs/modules/wave_b_clean_room_apps.md",
        "docs/assets/overview.png",
        "addons/complete_consolidation/README.md",
    ):
        assert re.search(pattern, docs_path), f"docs path unexpectedly triggers odoo: {docs_path}"
    for code_path in (
        ".github/workflows/ci.yml",
        "docker/versions.env",
        "tools/check_headers.py",
        "addons/complete_appraisal/__manifest__.py",
        "addons/complete_appraisal/models/appraisal_review.py",
        "addons/complete_appraisal/views/appraisal_views.xml",
        "addons/complete_appraisal/static/description/index.html",
        "provenance/complete_appraisal.yaml",
        "README.md.bak",
        "mydocs/note.txt",
    ):
        assert not re.search(pattern, code_path), f"code path unexpectedly skipped: {code_path}"
