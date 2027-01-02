# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Validate the manifests of the modules in addons/ and oca/."""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

from tools.gitfiles import tracked_files

NAME_RE = re.compile(r"^complete_[a-z0-9_]+$")
# Original module names that an approved spec package requires for database and
# dependency compatibility ([DB] in its model.md). Each entry needs the owner's
# approval at the slice's checkpoint.
COMPATIBILITY_NAMES = frozenset({
    "timer",  # slice 000
    "test_timer",  # slice 000
    "web_enterprise",  # slice 001a
    "web_mobile",  # slice 001c
    "hr_mobile",  # slice 001c
    "pos_hr_mobile",  # slice 001c
    "web_gantt",  # slice 002a
    "test_web_gantt",  # slice 002a
    "website_event_track_gantt",  # slice 002d
    "hr_gantt",  # slice 002d2-gantt-hr-rows
    "hr_attendance_gantt",  # slice 002d2-gantt-hr-rows
    "hr_holidays_gantt",  # slice 002e-gantt-time-off-views
    # Exact Apps Store technical names replacing CE to_buy=True Enterprise stubs
    "accountant",
    "web_studio",
    "timesheet_grid",
    "knowledge",
    "helpdesk",
    "hr_appraisal",
    "marketing_automation",
    "mrp_plm",
    "quality_control",
    "planning",
    "sale_subscription",
    "sign",
    "stock_barcode",
    "mrp_workorder",
    "web_grid",  # slice 005-grid-timesheet
    "web_cohort",  # slice 006-cohort-map-views
    "web_map",  # slice 006-cohort-map-views
    "spreadsheet_edition",  # slice 007-spreadsheet
    "spreadsheet_dashboard_edition",  # slice 007-spreadsheet
    "spreadsheet_edition_account",  # slice 007-spreadsheet
    "quality",  # slice 013-subs-quality-bankrec-docs
    "account_accountant",  # slice 013-subs-quality-bankrec-docs
    "documents",  # slice 013-subs-quality-bankrec-docs
    "appointment",  # slice 014-appointment
    "voip",  # slice 015-voip
    "social",  # slice 016-social
    "frontdesk",  # slice 017-frontdesk-whatsapp
    "whatsapp",  # slice 017-frontdesk-whatsapp
    "account_batch_payment",  # slice 018-consolidation-sepa
    "account_direct_debit",  # slice 018-consolidation-sepa
    "account_sepa_direct_debit",  # slice 018-consolidation-sepa
    "payment_sepa_direct_debit",  # slice 018-consolidation-sepa
    "approvals",  # slice 019-appraisal-approvals
    "sale_renting",  # slice 022-rental-room
    "room",  # slice 022-rental-room
    "data_cleaning",  # slice 023-worksheet-data-recycle
    "worksheet",  # slice 023-worksheet-data-recycle
    "quality_control_worksheet",  # slice 023-worksheet-data-recycle
    "maintenance_worksheet",  # slice 023-worksheet-data-recycle
    "l10n_tr_nilvera_edispatch_quality",  # slice 023b-l10n-tr-nilvera-bridges
    "l10n_tr_nilvera_einvoice_subscription_sale",  # slice 023b-l10n-tr-nilvera-bridges
    "account_reports",  # slice 024-account-reports
    "account_reports_cash_basis",  # slice 024-account-reports
    "account_reports_spreadsheet",  # slice 024-account-reports
    "website_helpdesk",  # slice 025-wave-e1a-website-helpdesk-knowledge-docs
    "website_helpdesk_forum",  # slice 025-wave-e1a-website-helpdesk-knowledge-docs
    "website_helpdesk_knowledge",  # slice 025-wave-e1a-website-helpdesk-knowledge-docs
    "website_helpdesk_livechat",  # slice 025-wave-e1a-website-helpdesk-knowledge-docs
    "website_helpdesk_slides",  # slice 025-wave-e1a-website-helpdesk-knowledge-docs
    "website_helpdesk_slides_forum",  # slice 025-wave-e1a-website-helpdesk-knowledge-docs
    "website_knowledge",  # slice 025-wave-e1a-website-helpdesk-knowledge-docs
    "website_documents",  # slice 025-wave-e1a-website-helpdesk-knowledge-docs
    "website_studio",  # slice 025-wave-e1a-website-helpdesk-knowledge-docs
    "website_sale_renting",  # slice 026-wave-e1b-website-appointment-renting-sub-events
    "website_sale_subscription",  # slice 026-wave-e1b-website-appointment-renting-sub-events
    "event_enterprise",  # slice 026-wave-e1b-website-appointment-renting-sub-events
    "event_social",  # slice 026-wave-e1b-website-appointment-renting-sub-events
    "documents_account",  # slice 027-wave-e2-documents-hubs
    "documents_account_peppol",  # slice 027-wave-e2-documents-hubs
    "documents_approvals",  # slice 027-wave-e2-documents-hubs
    "documents_fleet",  # slice 027-wave-e2-documents-hubs
    "documents_hr",  # slice 027-wave-e2-documents-hubs
    "documents_hr_holidays",  # slice 027-wave-e2-documents-hubs
    "documents_hr_recruitment",  # slice 027-wave-e2-documents-hubs
    "documents_hr_recruitment_sign",  # slice 027-wave-e2-documents-hubs
    "documents_hr_skills",  # slice 027-wave-e2-documents-hubs
    "documents_product",  # slice 027-wave-e2-documents-hubs
    "documents_project",  # slice 027-wave-e2-documents-hubs
    "documents_project_sale",  # slice 027-wave-e2-documents-hubs
    "documents_project_sign",  # slice 027-wave-e2-documents-hubs
    "documents_sign",  # slice 027-wave-e2-documents-hubs
    "documents_spreadsheet",  # slice 027b-wave-e2b-documents-spreadsheet
    "documents_spreadsheet_sign",  # slice 027b-wave-e2b-documents-spreadsheet
    "documents_spreadsheet_survey",  # slice 027b-wave-e2b-documents-spreadsheet
    "spreadsheet_dashboard_documents",  # slice 027b-wave-e2b-documents-spreadsheet
    "maintenance_enterprise",  # slice 028-wave-e3-ops-barcode-mrp-quality
    "mrp_maintenance",  # slice 028-wave-e3-ops-barcode-mrp-quality
    "mrp_subcontracting_quality",  # slice 028-wave-e3-ops-barcode-mrp-quality
    "mrp_workorder_plm",  # slice 028-wave-e3-ops-barcode-mrp-quality
    "purchase_mrp_workorder_quality",  # slice 028-wave-e3-ops-barcode-mrp-quality
    "purchase_quality_control",  # slice 028-wave-e3-ops-barcode-mrp-quality
    "quality_mrp",  # slice 028-wave-e3-ops-barcode-mrp-quality
    "quality_mrp_workorder",  # slice 028-wave-e3-ops-barcode-mrp-quality
    "quality_mrp_workorder_worksheet",  # slice 028-wave-e3-ops-barcode-mrp-quality
    "quality_repair",  # slice 028-wave-e3-ops-barcode-mrp-quality
    "stock_fleet_enterprise",  # slice 028-wave-e3-ops-barcode-mrp-quality
    "stock_barcode_fleet",  # slice 028b-wave-e3b-stock-barcode-bridges
    "stock_barcode_mrp",  # slice 028b-wave-e3b-stock-barcode-bridges
    "stock_barcode_mrp_subcontracting",  # slice 028b-wave-e3b-stock-barcode-bridges
    "stock_barcode_product_expiry",  # slice 028b-wave-e3b-stock-barcode-bridges
    "stock_barcode_quality_control",  # slice 028b-wave-e3b-stock-barcode-bridges
    "stock_barcode_quality_mrp",  # slice 028b-wave-e3b-stock-barcode-bridges
    "approvals_purchase",  # slice 029-wave-e4-sign-approvals-hr-bridges
    "approvals_purchase_stock",  # slice 029-wave-e4-sign-approvals-hr-bridges
    "hr_sign",  # slice 029-wave-e4-sign-approvals-hr-bridges
    "hr_recruitment_sign",  # slice 029-wave-e4-sign-approvals-hr-bridges
    "whatsapp_sign",  # slice 029-wave-e4-sign-approvals-hr-bridges
    "documents_hr_sign",  # slice 029-wave-e4-sign-approvals-hr-bridges
    "hr_appraisal_skills",  # slice 029-wave-e4-sign-approvals-hr-bridges
    "hr_appraisal_survey",  # slice 029-wave-e4-sign-approvals-hr-bridges
    "base_automation_hr",  # slice 029-wave-e4-sign-approvals-hr-bridges
    "account_iso20022",  # slice 030-wave-d2-account-core-engines
    "account_3way_match",  # slice 030-wave-d2-account-core-engines
    "account_inter_company_rules",  # slice 030-wave-d2-account-core-engines
    "account_fiscal_categories",  # slice 030-wave-d2-account-core-engines
    "account_transfer",  # slice 030-wave-d2-account-core-engines
    "analytic_enterprise",  # slice 030-wave-d2-account-core-engines
    "project_enterprise",  # slice 031-wave-d3-project-enterprise
    "project_enterprise_hr",  # slice 031-wave-d3-project-enterprise
    "project_forecast",  # slice 031-wave-d3-project-enterprise
    "sale_project_enterprise",  # slice 031-wave-d3-project-enterprise
    "sale_planning",  # slice 031-wave-d3-project-enterprise
    "sale_project_forecast",  # slice 031-wave-d3-project-enterprise
    "project_timesheet_forecast",  # slice 031-wave-d3-project-enterprise
    "sale_timesheet_enterprise",  # slice 032-wave-d4-field-service
    "planning_field_service",  # slice 032-wave-d4-field-service
    "planning_field_service_worksheet",  # slice 032-wave-d4-field-service
    "planning_field_service_stock",  # slice 032-wave-d4-field-service
    "planning_field_service_sale_timesheet",  # slice 032-wave-d4-field-service
    "planning_field_service_sale_stock",  # slice 032-wave-d4-field-service
    "planning_field_service_sale_worksheet",  # slice 032-wave-d4-field-service
    "planning_field_service_sale_timesheet_barcodes",  # slice 032-wave-d4-field-service
    "hr_payroll",  # slice 033-wave-d5-hr-payroll
    "hr_payroll_account",  # slice 033-wave-d5-hr-payroll
    "hr_contract_salary",  # slice 033-wave-d5-hr-payroll
    "hr_payroll_attendance",  # slice 033-wave-d5-hr-payroll
    "hr_payroll_expense",  # slice 033-wave-d5-hr-payroll
    "hr_payroll_fleet",  # slice 033-wave-d5-hr-payroll
    "hr_payroll_account_iso20022",  # slice 033-wave-d5-hr-payroll
    "documents_hr_payroll",  # slice 033-wave-d5-hr-payroll
    "mrp_mps",  # slice 034-wave-d6-mrp-mps-costing
    "mrp_account_enterprise",  # slice 034-wave-d6-mrp-mps-costing
    "mrp_subcontracting_enterprise",  # slice 034-wave-d6-mrp-mps-costing
    "mrp_subcontracting_account_enterprise",  # slice 034-wave-d6-mrp-mps-costing
    "mrp_workorder_hr_account",  # slice 034-wave-d6-mrp-mps-costing
    "stock_enterprise",  # slice 034-wave-d6-mrp-mps-costing
    "pos_enterprise",  # slice 035-wave-d7-pos-displays
    "pos_restaurant_preparation_display",  # slice 035-wave-d7-pos-displays
    "pos_order_tracking_display",  # slice 035-wave-d7-pos-displays
    "pos_self_order_preparation_display",  # slice 035-wave-d7-pos-displays
    "pos_online_payment_self_order_preparation_display",  # slice 035-wave-d7-pos-displays
    "pos_enterprise_sms_whatsapp",  # slice 035-wave-d7-pos-displays
    "pos_settle_due",  # slice 035-wave-d7-pos-displays
    "hr_recruitment_reports",  # slice 036-wave-d8-hr-referral-reports
    "hr_referral",  # slice 036-wave-d8-hr-referral-reports
    "partner_commission",  # slice 036-wave-d8-hr-referral-reports
    "equity",  # slice 037-wave-d9-equity-esg
    "esg",  # slice 037-wave-d9-equity-esg
    "esg_hr",  # slice 037-wave-d9-equity-esg
    "esg_hr_fleet",  # slice 037-wave-d9-equity-esg
    "account_intrastat",  # slice 038-wave-d10-compliance-imports-saas
    "account_saft",  # slice 038-wave-d10-compliance-imports-saas
    "account_saft_import",  # slice 038-wave-d10-compliance-imports-saas
    "account_base_import",  # slice 038-wave-d10-compliance-imports-saas
    "account_bank_statement_import_ofx",  # slice 038-wave-d10-compliance-imports-saas
    "account_bank_statement_import_qif",  # slice 038-wave-d10-compliance-imports-saas
    "account_external_tax",  # slice 038-wave-d10-compliance-imports-saas
    "product_unspsc",  # slice 038-wave-d10-compliance-imports-saas
    "databases",  # slice 038-wave-d10-compliance-imports-saas
    "databases_auth",  # slice 038-wave-d10-compliance-imports-saas
    "mail_enterprise",  # slice 038-wave-d10-compliance-imports-saas
    "website_enterprise",  # slice 038-wave-d10-compliance-imports-saas
    "website_sale_dashboard",  # slice 038-wave-d10-compliance-imports-saas
    "social_push_notifications",  # slice 038-wave-d10-compliance-imports-saas
    "crm_helpdesk",  # slice 039-wave-e5a-helpdesk-bridges
    "helpdesk_sale",  # slice 039-wave-e5a-helpdesk-bridges
    "helpdesk_account",  # slice 039-wave-e5a-helpdesk-bridges
    "helpdesk_holidays",  # slice 039-wave-e5a-helpdesk-bridges
    "helpdesk_mail_plugin",  # slice 039-wave-e5a-helpdesk-bridges
    "helpdesk_planning_field_service",  # slice 039-wave-e5a-helpdesk-bridges
    "helpdesk_stock",  # slice 039-wave-e5a-helpdesk-bridges
    "helpdesk_stock_account",  # slice 039-wave-e5a-helpdesk-bridges
    "helpdesk_repair",  # slice 039-wave-e5a-helpdesk-bridges
    "helpdesk_sale_loyalty",  # slice 039-wave-e5a-helpdesk-bridges
    "website_helpdesk_sale_loyalty",  # slice 039-wave-e5a-helpdesk-bridges
    "website_appointment",  # ee-parity-r1 P1-A appointment bridges
    "appointment_crm",  # ee-parity-r1 P1-A appointment bridges
    "appointment_hr_recruitment",  # ee-parity-r1 P1-A appointment bridges
    "project_sale_subscription",  # ee-parity-r1 EE-2 subscription/rental bridges
    "website_sale_renting_planning",  # ee-parity-r1 EE-2 subscription/rental bridges
    "appointment_account_payment",  # ee-parity-r1 EE-2 appointment bridges
    "website_appointment_crm",  # ee-parity-r1 EE-2 appointment bridges
    "helpdesk_sms",  # slice 039-wave-e5a-helpdesk-bridges
    "data_merge",  # slice ee1-p1b-data-merge
    "data_merge_crm",  # slice ee1-p1b-data-merge
    "data_merge_helpdesk",  # slice ee1-p1b-data-merge
    "data_merge_project",  # slice ee1-p1b-data-merge
    "data_merge_utm",  # slice ee1-p1b-data-merge
    "planning_holidays",  # slice ee2-holiday-bridges
    "project_holidays",  # slice ee2-holiday-bridges
    "timesheet_grid_holidays",  # slice ee2-holiday-bridges
    "website_sign",  # slice ee2-web-data
    "data_merge_stock_account",  # slice ee2-web-data
})
LICENSES = {"AGPL-3", "LGPL-3"}
OCA_AUTHOR = "Odoo Community Association"


def addon_dirs(addons: Path) -> list[Path]:
    """Return module directories; a missing directory, dotfiles and files are skipped.

    With git, a directory counts only when it holds a tracked or staged file.
    """
    addons = Path(addons)
    if not addons.is_dir():
        return []
    known = tracked_files(addons)
    modules = (p for p in addons.iterdir() if p.is_dir() and not p.name.startswith("."))
    if known is not None:
        owners = {name.split("/", 1)[0] for name in known if "/" in name}
        modules = (p for p in modules if p.name in owners)
    return sorted(modules)


def _load_manifest(manifest: Path) -> tuple[dict | None, str | None]:
    """Return the manifest dict, or ``None`` and the reason it cannot be read."""
    try:
        data = ast.literal_eval(manifest.read_text(encoding="utf-8"))
    except (ValueError, SyntaxError) as exc:
        return None, f"manifest is not a literal dict ({exc})"
    if not isinstance(data, dict):
        return None, "manifest is not a dict"
    return data, None


def check_manifests(addons: Path) -> list[str]:
    problems = []
    known = tracked_files(addons)
    for module in addon_dirs(addons):
        name = module.name
        if not NAME_RE.match(name) and name not in COMPATIBILITY_NAMES:
            problems.append(f"{name}: module name must match {NAME_RE.pattern}")
        manifest = module / "__manifest__.py"
        if not manifest.is_file() or (known is not None and f"{name}/__manifest__.py" not in known):
            problems.append(f"{name}: __manifest__.py missing")
            continue
        data, error = _load_manifest(manifest)
        if data is None:
            problems.append(f"{name}: {error}")
            continue
        if not str(data.get("version", "")).startswith("20.0."):
            problems.append(f"{name}: version must start with 20.0.")
        if data.get("license") not in LICENSES:
            problems.append(f"{name}: license must be one of {sorted(LICENSES)}")
        if data.get("installable") is not True:
            problems.append(f"{name}: installable must be true")
    return problems


def oca_module_dirs(oca: Path, *, include_untracked: bool = False) -> list[Path]:
    """Return the module directories under ``oca/``: those that hold a ``__manifest__.py``.

    With git, only a manifest that git knows (tracked or staged) counts, unless
    ``include_untracked`` is set; files such as ``oca/SOURCES.md`` and dot
    directories are skipped. A missing directory has no modules.
    """
    oca = Path(oca)
    if not oca.is_dir():
        return []
    known = None if include_untracked else tracked_files(oca)
    modules = []
    for path in sorted(oca.iterdir()):
        if not path.is_dir() or path.name.startswith("."):
            continue
        if not (path / "__manifest__.py").is_file():
            continue
        if known is not None and f"{path.name}/__manifest__.py" not in known:
            continue
        modules.append(path)
    return modules


def check_oca_manifests(oca: Path) -> list[str]:
    """Check the manifests of the modules ported from the OCA.

    Any module name is allowed (modules keep their upstream names). ``installable``
    may be absent: Odoo then treats the module as installable, so absent counts as true.
    """
    problems = []
    for module in oca_module_dirs(oca):
        name = f"oca/{module.name}"
        data, error = _load_manifest(module / "__manifest__.py")
        if data is None:
            problems.append(f"{name}: {error}")
            continue
        if not str(data.get("version", "")).startswith("20.0."):
            problems.append(
                f"{name}: version must start with 20.0. (20.0 + upstream's last three numbers)"
            )
        if data.get("license") not in LICENSES:
            problems.append(f"{name}: license must be one of {sorted(LICENSES)}")
        if data.get("installable", True) is not True:
            problems.append(f"{name}: installable must be true (or absent)")
        author = data.get("author")
        if not isinstance(author, str) or OCA_AUTHOR not in author:
            problems.append(f"{name}: author must name the {OCA_AUTHOR} (OCA)")
    return problems


def check_upstream_manifests(upstream: Path) -> list[str]:
    """Check the manifests of upstream open-source modules under ``upstream/``.

    Modules keep their upstream names, authors, and LGPL-3/AGPL-3 licence notices.
    """
    problems = []
    for module in oca_module_dirs(upstream):
        name = f"upstream/{module.name}"
        data, error = _load_manifest(module / "__manifest__.py")
        if data is None:
            problems.append(f"{name}: {error}")
            continue
        if not str(data.get("version", "")).startswith("20.0."):
            problems.append(
                f"{name}: version must start with 20.0."
            )
        if data.get("license") not in LICENSES:
            problems.append(f"{name}: license must be one of {sorted(LICENSES)}")
        if data.get("installable", True) is not True:
            problems.append(f"{name}: installable must be true (or absent)")
        author = data.get("author")
        if not isinstance(author, str) or not author.strip():
            problems.append(f"{name}: author must be a non-empty string naming upstream")
    return problems


def main() -> int:
    problems = (
        check_manifests(Path.cwd() / "addons")
        + check_oca_manifests(Path.cwd() / "oca")
        + check_upstream_manifests(Path.cwd() / "upstream")
    )
    for problem in problems:
        print(problem)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
