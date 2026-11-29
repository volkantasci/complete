# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Lean, deterministic dev and CI runner for Complete (static gates + fast template-DB tests)."""

from __future__ import annotations

import argparse
import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

TEMPLATE_DB = "complete_tpl_tr"
FAILURE_RE = re.compile(r": (FAIL|ERROR): ")
SUMMARY_RE = re.compile(r"odoo\.tests\.result: 0 failed, 0 error\(s\) of [1-9][0-9]* tests")


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def load_env(root: Path) -> dict[str, str]:
    """Load docker/versions.env and docker/.env into a child environment mapping."""
    env = dict(os.environ)
    for rel in ("docker/versions.env", "docker/.env"):
        path = root / rel
        if not path.is_file():
            continue
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            env.setdefault(key.strip(), value.strip())
    return env


def list_addon_modules(root: Path) -> list[str]:
    addons = root / "addons"
    if not addons.is_dir():
        return []
    return sorted(
        d.name for d in addons.iterdir() if d.is_dir() and not d.name.startswith(".")
    )


def list_oca_modules(root: Path) -> list[str]:
    oca = root / "oca"
    if not oca.is_dir():
        return []
    return sorted(
        d.name
        for d in oca.iterdir()
        if d.is_dir() and not d.name.startswith(".") and (d / "__manifest__.py").is_file()
    )


def list_upstream_modules(root: Path) -> list[str]:
    upstream = root / "upstream"
    if not upstream.is_dir():
        return []
    return sorted(
        d.name
        for d in upstream.iterdir()
        if d.is_dir() and not d.name.startswith(".") and (d / "__manifest__.py").is_file()
    )


def list_accounting_modules(root: Path) -> list[str]:
    """Return OCA modules, upstream TR modules, plus complete_l10n_tr_* modules."""
    tr_mods = [m for m in list_addon_modules(root) if m.startswith("complete_l10n_tr_")]
    up_tr = [m for m in list_upstream_modules(root) if m.startswith("l10n_tr_")]
    return sorted({*list_oca_modules(root), *up_tr, *tr_mods})


def evaluate_odoo_log(log_text: str) -> tuple[bool, list[str], str | None]:
    """Apply the CI workflow's pass/fail criteria to an Odoo test log."""
    failures = [line for line in log_text.splitlines() if FAILURE_RE.search(line)]
    summary_match = None
    for line in log_text.splitlines():
        if "odoo.tests.result:" in line:
            summary_match = line.strip()
    has_passing_summary = bool(SUMMARY_RE.search(log_text))
    ok = (not failures) and has_passing_summary
    return ok, failures, summary_match


def _compose_cmd(root: Path) -> list[str]:
    return ["podman", "compose", "-f", str(root / "docker" / "compose.yaml")]


def _run(
    cmd: list[str], cwd: Path, env: dict[str, str], check: bool = True
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, env=env, text=True, check=check)


def _psql(
    root: Path, env: dict[str, str], sql: str, capture: bool = False
) -> subprocess.CompletedProcess[str]:
    user = env.get("POSTGRES_USER", "odoo")
    db = env.get("POSTGRES_DB", "postgres")
    cmd = [
        *_compose_cmd(root),
        "exec",
        "-T",
        "db",
        "psql",
        "-U",
        user,
        "-d",
        db,
        "-tAc",
        sql,
    ]
    return subprocess.run(
        cmd,
        cwd=root,
        env=env,
        text=True,
        capture_output=capture,
        check=True,
    )


def _ensure_db_up(root: Path, env: dict[str, str]) -> None:
    _run([*_compose_cmd(root), "up", "-d", "db"], cwd=root, env=env)
    user = env.get("POSTGRES_USER", "odoo")
    db = env.get("POSTGRES_DB", "postgres")
    for _ in range(90):
        res = subprocess.run(
            [*_compose_cmd(root), "exec", "-T", "db", "pg_isready", "-U", user, "-d", db],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
        )
        if res.returncode == 0:
            return
        time.sleep(1)
    raise RuntimeError("Postgres service did not become ready in time")


def _db_exists(root: Path, env: dict[str, str], dbname: str) -> bool:
    res = _psql(
        root,
        env,
        f"SELECT 1 FROM pg_database WHERE datname = '{dbname}';",
        capture=True,
    )
    return res.stdout.strip() == "1"


def _drop_db(root: Path, env: dict[str, str], dbname: str) -> None:
    if not _db_exists(root, env, dbname):
        return
    _psql(
        root,
        env,
        f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '{dbname}';",
    )
    _psql(root, env, f'ALTER DATABASE "{dbname}" IS_TEMPLATE false;')
    _psql(root, env, f'DROP DATABASE IF EXISTS "{dbname}";')


def _cleanup_filestore(root: Path, env: dict[str, str], dbname: str) -> None:
    target = f"/var/lib/odoo/filestore/{dbname}"
    subprocess.run(
        [
            *_compose_cmd(root),
            "run",
            "--rm",
            "-T",
            "--entrypoint",
            "rm",
            "odoo",
            "-rf",
            target,
        ],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
    )


def cmd_gate(args: argparse.Namespace) -> int:
    root = repo_root()
    venv_bin = root / ".venv" / "bin"
    py = str(venv_bin / "python") if (venv_bin / "python").is_file() else sys.executable
    ruff = str(venv_bin / "ruff") if (venv_bin / "ruff").is_file() else "ruff"
    pytest_bin = str(venv_bin / "pytest") if (venv_bin / "pytest").is_file() else "pytest"

    steps = [
        ("ruff", [ruff, "check", "."]),
        ("pytest", [pytest_bin, "-q"]),
        ("check_headers", [py, "-m", "tools.check_headers"]),
        ("check_manifests", [py, "-m", "tools.check_manifests"]),
        ("check_sources", [py, "-m", "tools.check_sources"]),
        ("check_provenance", [py, "-m", "tools.check_provenance"]),
        ("check_docs_links", [py, "-m", "tools.check_docs_links"]),
    ]
    for label, cmd in steps:
        print(f"==> {label}")
        res = subprocess.run(cmd, cwd=root)
        if res.returncode != 0:
            print(f"FAILED: {label} (exit {res.returncode})", file=sys.stderr)
            return res.returncode
    print("ALL STATIC GATES PASSED")
    return 0


def cmd_template_tr(args: argparse.Namespace) -> int:
    root = repo_root()
    env = load_env(root)
    _ensure_db_up(root, env)
    if _db_exists(root, env, TEMPLATE_DB):
        if not args.rebuild:
            print(f"Template DB '{TEMPLATE_DB}' already exists (use --rebuild to refresh).")
            return 0
        print(f"Dropping existing template DB '{TEMPLATE_DB}'...")
        _drop_db(root, env, TEMPLATE_DB)
        _cleanup_filestore(root, env, TEMPLATE_DB)

    base_mods = sorted({"l10n_tr", "web_enterprise", *list_oca_modules(root)})
    mod_arg = ",".join(base_mods)
    print(f"Building template DB '{TEMPLATE_DB}' with {len(base_mods)} base/OCA modules...")
    cmd = [
        *_compose_cmd(root),
        "run",
        "--rm",
        "-T",
        "odoo",
        "odoo",
        "-d",
        TEMPLATE_DB,
        "-i",
        mod_arg,
        "--with-demo" if args.with_demo else "--without-demo",
        "--stop-after-init",
    ]
    res = subprocess.run(cmd, cwd=root, env=env)
    if res.returncode != 0:
        return res.returncode
    _psql(root, env, f'ALTER DATABASE "{TEMPLATE_DB}" IS_TEMPLATE true;')
    print(f"Template DB '{TEMPLATE_DB}' is ready.")
    return 0


def cmd_test_fast(args: argparse.Namespace) -> int:
    root = repo_root()
    env = load_env(root)
    modules = [m.strip() for m in args.modules.split(",") if m.strip()]
    if not modules:
        print("No modules specified.", file=sys.stderr)
        return 2

    _ensure_db_up(root, env)
    if not _db_exists(root, env, TEMPLATE_DB):
        print(f"Template DB '{TEMPLATE_DB}' not found; building it once...")
        rc = cmd_template_tr(argparse.Namespace(rebuild=False, with_demo=False))
        if rc != 0:
            return rc

    tmp_db = f"fast_{int(time.time())}_{os.getpid()}"
    tags = ",".join(f"/{m}" for m in modules)
    flag = "-u" if args.update else "-i"
    mod_arg = ",".join(modules)
    log_dir = root / ".cache"
    log_dir.mkdir(exist_ok=True)
    log_file = log_dir / f"{tmp_db}.log"

    try:
        t0 = time.monotonic()
        _psql(root, env, f'CREATE DATABASE "{tmp_db}" WITH TEMPLATE "{TEMPLATE_DB}";')
        src_fs = f"/var/lib/odoo/filestore/{TEMPLATE_DB}"
        dst_fs = f"/var/lib/odoo/filestore/{tmp_db}"
        shell_cmd = (
            f"if [ -d {shlex.quote(src_fs)} ]; then "
            f"cp -a {shlex.quote(src_fs)} {shlex.quote(dst_fs)}; fi && "
            f"exec /entrypoint.sh odoo -d {shlex.quote(tmp_db)} {flag} {shlex.quote(mod_arg)} "
            f"--test-tags {shlex.quote(tags)} --stop-after-init"
        )
        cmd = [
            *_compose_cmd(root),
            "run",
            "--rm",
            "-T",
            "--entrypoint",
            "sh",
            "odoo",
            "-c",
            shell_cmd,
        ]
        proc = subprocess.run(
            cmd,
            cwd=root,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        elapsed = time.monotonic() - t0
        log_file.write_text(proc.stdout, encoding="utf-8")
        ok, failures, summary = evaluate_odoo_log(proc.stdout)
        print(f"Modules: {mod_arg} | Elapsed: {elapsed:.1f}s | Exit: {proc.returncode}")
        if summary:
            print(summary)
        if not ok or proc.returncode != 0:
            print(f"FAILURES ({len(failures)}), full log: {log_file}", file=sys.stderr)
            for line in failures[:25]:
                print(" ", line, file=sys.stderr)
            if not failures:
                tail = proc.stdout.splitlines()[-40:]
                print("\n".join(tail), file=sys.stderr)
            return 1
        return 0
    finally:
        if not args.keep_db:
            _drop_db(root, env, tmp_db)
            _cleanup_filestore(root, env, tmp_db)


def _run_module_suite(modules: list[str], db_prefix: str, keep_db: bool) -> int:
    root = repo_root()
    env = load_env(root)
    _ensure_db_up(root, env)
    if not modules:
        print("No modules matched.")
        return 0
    mod_arg = ",".join(modules)
    tags = ",".join(f"/{m}" for m in modules)
    tmp_db = f"{db_prefix}_{int(time.time())}"
    log_dir = root / ".cache"
    log_dir.mkdir(exist_ok=True)
    log_file = log_dir / f"{tmp_db}.log"

    try:
        t0 = time.monotonic()
        cmd = [
            *_compose_cmd(root),
            "run",
            "--rm",
            "-T",
            "odoo",
            "odoo",
            "-d",
            tmp_db,
            "-i",
            f"{mod_arg},l10n_tr",
            "--test-tags",
            tags,
            "--stop-after-init",
        ]
        proc = subprocess.run(
            cmd,
            cwd=root,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        elapsed = time.monotonic() - t0
        log_file.write_text(proc.stdout, encoding="utf-8")
        ok, failures, summary = evaluate_odoo_log(proc.stdout)
        print(f"Modules ({len(modules)}) | Elapsed: {elapsed:.1f}s | Exit: {proc.returncode}")
        if summary:
            print(summary)
        if not ok or proc.returncode != 0:
            print(f"FAILURES ({len(failures)}), full log: {log_file}", file=sys.stderr)
            for line in failures[:30]:
                print(" ", line, file=sys.stderr)
            return 1
        return 0
    finally:
        if not keep_db:
            _drop_db(root, env, tmp_db)
            _cleanup_filestore(root, env, tmp_db)


def cmd_test_all(args: argparse.Namespace) -> int:
    root = repo_root()
    modules = sorted(
        {*list_addon_modules(root), *list_oca_modules(root), *list_upstream_modules(root)}
    )
    return _run_module_suite(modules, "ci_local", args.keep_db)


def cmd_test_accounting(args: argparse.Namespace) -> int:
    root = repo_root()
    return _run_module_suite(list_accounting_modules(root), "ci_acct", args.keep_db)


def cmd_clean_dbs(args: argparse.Namespace) -> int:
    root = repo_root()
    env = load_env(root)
    _ensure_db_up(root, env)
    res = _psql(
        root,
        env,
        "SELECT datname FROM pg_database "
        "WHERE datname LIKE 'fast_%' OR datname LIKE 'test_%' "
        "OR datname LIKE 'ci_local_%' OR datname LIKE 'ci_acct_%';",
        capture=True,
    )
    names = [line.strip() for line in res.stdout.splitlines() if line.strip()]
    for name in names:
        _drop_db(root, env, name)
        _cleanup_filestore(root, env, name)
        print(f"Dropped {name}")
    if not names:
        print("No stale test databases found.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m tools.dev_runner", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("gate", help="run all local static CI checks").set_defaults(func=cmd_gate)

    tpl = sub.add_parser("template-tr", help="create or refresh the Odoo 20 TR/OCA template DB")
    tpl.add_argument("--rebuild", action="store_true", help="drop and recreate the template DB")
    tpl.add_argument("--with-demo", action="store_true", help="load demo data into the template DB")
    tpl.set_defaults(func=cmd_template_tr)

    fast = sub.add_parser("test-fast", help="clone template DB and test specific modules quickly")
    fast.add_argument("modules", help="comma-separated module names to install/update and test")
    fast.add_argument(
        "--update", action="store_true", help="use -u instead of -i (module in template)"
    )
    fast.add_argument("--keep-db", action="store_true", help="do not drop the cloned test DB")
    fast.set_defaults(func=cmd_test_fast)

    all_p = sub.add_parser("test-all", help="run the full CI Odoo test suite locally")
    all_p.add_argument("--keep-db", action="store_true", help="do not drop the temporary DB")
    all_p.set_defaults(func=cmd_test_all)

    acct_p = sub.add_parser("test-accounting", help="test all OCA + complete_l10n_tr_* modules")
    acct_p.add_argument("--keep-db", action="store_true", help="do not drop the temporary DB")
    acct_p.set_defaults(func=cmd_test_accounting)

    sub.add_parser("clean-dbs", help="drop stale fast_*/test_*/ci_local_* databases").set_defaults(
        func=cmd_clean_dbs
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
