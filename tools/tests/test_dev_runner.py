# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Unit tests for tools.dev_runner."""

from __future__ import annotations

from tools.dev_runner import (
    evaluate_odoo_log,
    list_accounting_modules,
    list_addon_modules,
    list_oca_modules,
    list_upstream_modules,
    load_env,
)


def test_list_addon_and_oca_modules(tmp_path):
    (tmp_path / "addons/complete_a").mkdir(parents=True)
    (tmp_path / "addons/complete_l10n_tr_demo").mkdir(parents=True)
    (tmp_path / "addons/.hidden").mkdir(parents=True)
    (tmp_path / "oca/mod_b").mkdir(parents=True)
    (tmp_path / "oca/mod_b/__manifest__.py").write_text("{}\n", encoding="utf-8")
    (tmp_path / "oca/notes").mkdir(parents=True)
    (tmp_path / "oca/SOURCES.md").write_text("x\n", encoding="utf-8")
    (tmp_path / "upstream/l10n_tr_nilvera").mkdir(parents=True)
    (tmp_path / "upstream/l10n_tr_nilvera/__manifest__.py").write_text("{}\n", encoding="utf-8")
    (tmp_path / "upstream/SOURCES.md").write_text("x\n", encoding="utf-8")
    assert list_addon_modules(tmp_path) == ["complete_a", "complete_l10n_tr_demo"]
    assert list_oca_modules(tmp_path) == ["mod_b"]
    assert list_upstream_modules(tmp_path) == ["l10n_tr_nilvera"]
    assert list_accounting_modules(tmp_path) == [
        "complete_l10n_tr_demo",
        "l10n_tr_nilvera",
        "mod_b",
    ]


def test_load_env_reads_versions_and_dotenv(tmp_path, monkeypatch):
    monkeypatch.delenv("ODOO_RELEASE", raising=False)
    monkeypatch.delenv("POSTGRES_USER", raising=False)
    (tmp_path / "docker").mkdir()
    (tmp_path / "docker/versions.env").write_text("ODOO_RELEASE=20261106\n", encoding="utf-8")
    (tmp_path / "docker/.env").write_text("# comment\nPOSTGRES_USER=odoo\n", encoding="utf-8")
    env = load_env(tmp_path)
    assert env["ODOO_RELEASE"] == "20261106"
    assert env["POSTGRES_USER"] == "odoo"


def test_evaluate_odoo_log_pass_and_fail():
    pass_log = (
        "2026-11-29 01:00:00 INFO db odoo.tests.result: "
        "0 failed, 0 error(s) of 42 tests when loading database 'db'\n"
    )
    ok, failures, summary = evaluate_odoo_log(pass_log)
    assert ok is True
    assert failures == []
    assert summary and "42 tests" in summary

    fail_log = (
        "2026-11-29 01:00:00 ERROR db odoo.addons.mod.tests: FAIL: TestX.test_one\n"
        "2026-11-29 01:00:01 INFO db odoo.tests.result: "
        "1 failed, 0 error(s) of 42 tests when loading database 'db'\n"
    )
    ok2, failures2, _ = evaluate_odoo_log(fail_log)
    assert ok2 is False
    assert len(failures2) == 1

    zero_log = (
        "2026-11-29 01:00:00 INFO db odoo.tests.result: "
        "0 failed, 0 error(s) of 0 tests when loading database 'db'\n"
    )
    ok3, _, _ = evaluate_odoo_log(zero_log)
    assert ok3 is False
