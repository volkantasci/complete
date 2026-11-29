# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Monthly Turkish GİB e-Defter ledger package model and workflow."""

from __future__ import annotations

import calendar
import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools.binary import BinaryBytes

from .edefter_xml import (
    build_berat_xml,
    build_defter_raporu_xml,
    build_edefter_bundle_zip,
    build_edefter_filename,
    build_kebir_xml,
    build_yevmiye_xml,
    check_edefter_schematron,
    compute_main_account_summary,
    compute_tax_detail_totals,
    validate_edefter_xml,
)
from .res_company import extract_building_number, normalize_tr_identifier

MONTH_SELECTION = [
    ("01", "January"),
    ("02", "February"),
    ("03", "March"),
    ("04", "April"),
    ("05", "May"),
    ("06", "June"),
    ("07", "July"),
    ("08", "August"),
    ("09", "September"),
    ("10", "October"),
    ("11", "November"),
    ("12", "December"),
]

STATE_SELECTION = [
    ("draft", "Draft"),
    ("generated", "Generated"),
    ("validated", "Validated"),
    ("locked", "Locked"),
]

IMMUTABLE_STATES = ("validated", "locked")
ALLOWED_CONFIRMED_WRITE_FIELDS = {"state", "notes"}
ACCOUNT_MAIN_DIGITS_RE = re.compile(r"^([0-9]{3})")


def split_turkish_account_code(code: str, name: str, main_names: dict[str, str]):
    """Split an Odoo account code into ``(main_id, main_name, sub_id, sub_name)``.

    GİB e-Defter requires ``accountMainID`` to be 3 (or 4) characters and any
    ``accountSubID`` to start with ``accountMainID``.
    """
    raw = (code or "").strip()
    match = ACCOUNT_MAIN_DIGITS_RE.match(raw)
    if not match:
        return "", "", "", ""
    main_id = match.group(1)
    main_name = main_names.get(main_id) or (name or main_id).strip()
    if raw == main_id:
        return main_id, main_name, "", ""
    return main_id, main_name, raw, (name or raw).strip()


class CompleteTrEdefter(models.Model):
    _name = "complete.tr.edefter"
    _description = "Türkiye GİB e-Defter Monthly Package"
    _order = "year desc, month desc, part_number desc, id desc"

    name = fields.Char(string="Reference", compute="_compute_name", store=True)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    currency_id = fields.Many2one(
        related="company_id.currency_id",
        string="Currency",
        readonly=True,
    )
    year = fields.Integer(
        string="Year",
        required=True,
        default=lambda self: fields.Date.context_today(self).year,
    )
    month = fields.Selection(
        selection=MONTH_SELECTION,
        string="Month",
        required=True,
        default=lambda self: f"{fields.Date.context_today(self).month:02d}",
    )
    part_number = fields.Integer(
        string="Part Number",
        default=0,
        required=True,
        help="0 for a single full-month file (000000), or 1+ for split parts.",
    )
    date_from = fields.Date(string="Period Start", compute="_compute_dates", store=True)
    date_to = fields.Date(string="Period End", compute="_compute_dates", store=True)
    period_code = fields.Char(string="Period Code", compute="_compute_dates", store=True)
    creation_date = fields.Date(
        string="Creation Date",
        default=fields.Date.context_today,
        help="Written to gl-cor:creationDate; must be >= Period End per GİB Schematron.",
    )
    strict_no_drafts = fields.Boolean(
        string="Block on Draft Entries",
        default=True,
        help="Refuse XML generation if unposted draft journal entries exist in the period.",
    )
    state = fields.Selection(
        selection=STATE_SELECTION,
        string="Status",
        default="draft",
        required=True,
        copy=False,
    )

    # Summary totals
    entry_count = fields.Integer(string="Journal Entries", readonly=True, copy=False)
    line_count = fields.Integer(string="Journal Lines", readonly=True, copy=False)
    account_count = fields.Integer(string="Main Accounts", readonly=True, copy=False)
    total_debit = fields.Monetary(string="Total Debit", readonly=True, copy=False)
    total_credit = fields.Monetary(string="Total Credit", readonly=True, copy=False)

    # Generated XML files (stored via Odoo 20 BinaryBytes)
    yevmiye_filename = fields.Char(string="Yevmiye Filename", readonly=True, copy=False)
    yevmiye_xml = fields.Binary(string="Yevmiye XML (Y)", readonly=True, copy=False)
    yevmiye_sha256 = fields.Char(string="Yevmiye SHA-256", readonly=True, copy=False)

    kebir_filename = fields.Char(string="Kebir Filename", readonly=True, copy=False)
    kebir_xml = fields.Binary(string="Kebir XML (K)", readonly=True, copy=False)
    kebir_sha256 = fields.Char(string="Kebir SHA-256", readonly=True, copy=False)

    yevmiye_berat_filename = fields.Char(
        string="Yevmiye Berat Filename", readonly=True, copy=False
    )
    yevmiye_berat_xml = fields.Binary(string="Yevmiye Berat XML (YB)", readonly=True, copy=False)

    kebir_berat_filename = fields.Char(string="Kebir Berat Filename", readonly=True, copy=False)
    kebir_berat_xml = fields.Binary(string="Kebir Berat XML (KB)", readonly=True, copy=False)

    defter_raporu_filename = fields.Char(
        string="Defter Raporu Filename", readonly=True, copy=False
    )
    defter_raporu_xml = fields.Binary(string="Defter Raporu XML (DR)", readonly=True, copy=False)

    bundle_zip_filename = fields.Char(string="ZIP Package Filename", readonly=True, copy=False)
    bundle_zip = fields.Binary(string="GİB e-Defter ZIP Bundle", readonly=True, copy=False)

    validation_ok = fields.Boolean(string="XSD & Schematron Valid", readonly=True, copy=False)
    validation_log = fields.Text(string="Validation Report", readonly=True, copy=False)
    notes = fields.Text(string="Notes")

    summary_line_ids = fields.One2many(
        "complete.tr.edefter.account.summary",
        "edefter_id",
        string="Main Account Movements",
        readonly=True,
        copy=False,
    )

    @api.depends("company_id", "year", "month", "part_number")
    def _compute_name(self):
        for rec in self:
            if rec.year and rec.month:
                rec.name = f"e-Defter {rec.year}/{rec.month} (#{rec.part_number:06d})"
            else:
                rec.name = "e-Defter"

    @api.depends("year", "month")
    def _compute_dates(self):
        for rec in self:
            if rec.year and rec.month:
                month_int = int(rec.month)
                last_day = calendar.monthrange(rec.year, month_int)[1]
                rec.date_from = date(rec.year, month_int, 1)
                rec.date_to = date(rec.year, month_int, last_day)
                rec.period_code = f"{rec.year}{rec.month}"
            else:
                rec.date_from = False
                rec.date_to = False
                rec.period_code = False

    @api.constrains("year", "part_number")
    def _check_bounds(self):
        for rec in self:
            if rec.year < 2012 or rec.year > 2100:
                raise UserError(self.env._("e-Defter year must be between 2012 and 2100."))
            if rec.part_number < 0 or rec.part_number > 999999:
                raise UserError(self.env._("Part number must be between 0 and 999999."))

    def _check_no_duplicate(self):
        for rec in self:
            dup = self.search(
                [
                    ("id", "!=", rec.id),
                    ("company_id", "=", rec.company_id.id),
                    ("year", "=", rec.year),
                    ("month", "=", rec.month),
                    ("part_number", "=", rec.part_number),
                ],
                limit=1,
            )
            if dup:
                raise UserError(
                    self.env._(
                        "An e-Defter package already exists for %(company)s "
                        "%(year)s/%(month)s part %(part)06d.",
                        company=rec.company_id.display_name,
                        year=rec.year,
                        month=rec.month,
                        part=rec.part_number,
                    )
                )

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._check_no_duplicate()
        return records

    def write(self, vals):
        if not self.env.context.get("complete_tr_edefter_internal"):
            disallowed = set(vals) - ALLOWED_CONFIRMED_WRITE_FIELDS
            if disallowed and any(rec.state in IMMUTABLE_STATES for rec in self):
                raise UserError(
                    self.env._(
                        "Validated or locked e-Defter packages cannot be modified. "
                        "Reset to draft first (if not locked)."
                    )
                )
        res = super().write(vals)
        if any(key in vals for key in ("company_id", "year", "month", "part_number")):
            self._check_no_duplicate()
        return res

    def unlink(self):
        if any(rec.state in IMMUTABLE_STATES for rec in self):
            raise UserError(
                self.env._("Validated or locked e-Defter packages cannot be deleted.")
            )
        return super().unlink()

    def _build_company_metadata(self) -> dict:
        """Validate and return GİB entityInformation/documentInfo metadata dict."""
        self.ensure_one()
        root = self.company_id._tr_book_root()
        partner = root.partner_id
        missing: list[str] = []

        vkn = normalize_tr_identifier(partner.vat)
        if not vkn:
            missing.append(self.env._("Company 10-digit VKN or 11-digit TCKN (VAT)"))
        company_name = (root.name or "").strip()
        if len(company_name) < 2:
            missing.append(self.env._("Company name (min 2 characters)"))
        phone = (partner.phone or "").strip()
        if not phone:
            missing.append(self.env._("Company phone"))
        email = (partner.email or "").strip()
        if not email:
            missing.append(self.env._("Company email"))
        website = (partner.website or "").strip()
        if not website:
            missing.append(self.env._("Company website"))
        street = (partner.street or "").strip()
        if not street:
            missing.append(self.env._("Company street address"))
        building_no = extract_building_number(street, root.tr_edefter_building_no)
        if not building_no:
            missing.append(self.env._("Company building number (e-Defter Building No.)"))
        city = (partner.city or (partner.state_id.name if partner.state_id else "") or "").strip()
        if not city:
            missing.append(self.env._("Company city"))
        zip_code = (partner.zip or "").strip()
        if not zip_code:
            missing.append(self.env._("Company postal code"))
        country = (partner.country_id.name if partner.country_id else "Türkiye").strip()
        nace = (root.tr_edefter_nace_code or "").strip()
        if not nace:
            missing.append(self.env._("e-Defter NACE Activity Code"))

        accountant = root.tr_edefter_accountant_partner_id
        if not accountant or not (accountant.name or "").strip():
            missing.append(self.env._("e-Defter Accountant (SMMM / YMMM)"))
        acc_contract = (root.tr_edefter_accountant_contract or "").strip()
        if not acc_contract:
            missing.append(self.env._("Accountant Engagement Description"))

        branch_no = (root.tr_edefter_branch_no or "").strip()
        branch_name = (root.tr_edefter_branch_name or "").strip()
        if bool(branch_no) != bool(branch_name):
            missing.append(self.env._("Both Branch No. (4 digits) and Branch Name together"))
        elif branch_no and not re.fullmatch(r"[0-9]{4}", branch_no):
            missing.append(self.env._("Branch No. must be exactly 4 digits"))
        elif branch_name and len(branch_name) < 2:
            missing.append(self.env._("Branch Name must be at least 2 characters"))

        if missing:
            raise UserError(
                self.env._(
                    "Missing required GİB e-Defter configuration for %(company)s:\n- %(items)s",
                    company=root.display_name,
                    items="\n- ".join(missing),
                )
            )

        fy_start, fy_end = root._tr_book_fiscal_year(self.date_from)
        c_date = self.creation_date or fields.Date.context_today(self)
        if c_date < self.date_to:
            c_date = self.date_to

        sw_vkn = normalize_tr_identifier(root.tr_edefter_software_vkn) or vkn
        sw_vendor = (root.tr_edefter_software_vendor or "Complete").strip()
        creator = (root.tr_edefter_creator_name or self.env.user.name or "Admin").strip()
        if len(creator) < 2:
            creator = f"{creator}_"

        acc_street = (accountant.street or "").strip()
        return {
            "vkn": vkn,
            "company_name": company_name,
            "phone": phone,
            "email": email,
            "website": website,
            "street": street,
            "street2": (partner.street2 or "").strip(),
            "building_no": building_no,
            "city": city,
            "zip": zip_code,
            "country": country,
            "nace_code": nace,
            "branch_no": branch_no,
            "branch_name": branch_name,
            "fiscal_year_start": fy_start.isoformat(),
            "fiscal_year_end": fy_end.isoformat(),
            "period_start": self.date_from.isoformat(),
            "period_end": self.date_to.isoformat(),
            "period_code": self.period_code,
            "part_no": self.part_number,
            "creation_date": c_date.isoformat(),
            "creator": creator,
            "source_application": f"{sw_vkn}##{sw_vendor}##Complete e-Defter##20.0",
            "accountant_name": accountant.name.strip(),
            "accountant_contract": acc_contract,
            "accountant_street": acc_street,
            "accountant_building_no": extract_building_number(acc_street),
            "accountant_city": (accountant.city or "").strip(),
            "accountant_zip": (accountant.zip or "").strip(),
            "accountant_country": (
                accountant.country_id.name if accountant.country_id else "Türkiye"
            ).strip(),
            "accountant_phone": (accountant.phone or "").strip(),
            "accountant_email": (accountant.email or "").strip(),
            "include_tax_detail": bool(root.tr_edefter_include_tax_detail),
        }

    def _collect_period_entries(self) -> tuple[list[dict], int]:
        """Load posted moves for the period in gapless legal-book order.

        Returns ``(entries, total_line_count)`` ready for ``build_yevmiye_xml`` and
        ``build_kebir_xml``.
        """
        self.ensure_one()
        root = self.company_id._tr_book_root()
        companies = root._tr_book_companies()
        fy_start, fy_end = root._tr_book_fiscal_year(self.date_from)

        if self.strict_no_drafts:
            draft_count = self.env["account.move"].search_count(
                [
                    ("company_id", "in", companies.ids),
                    ("state", "=", "draft"),
                    ("date", ">=", self.date_from),
                    ("date", "<=", self.date_to),
                ]
            )
            if draft_count:
                raise UserError(
                    self.env._(
                        "There are %(count)s unposted draft journal entries in %(period)s. "
                        "Post or remove them before generating e-Defter.",
                        count=draft_count,
                        period=f"{self.year}/{self.month}",
                    )
                )

        # Build main-account lookup from company chart (3-digit prefix -> name)
        all_accounts = self.env["account.account"].with_company(root).search([])
        main_names: dict[str, str] = {}
        for acc in all_accounts:
            code = (acc.code or "").strip()
            if len(code) == 3 and code.isdigit():
                main_names[code] = (acc.name or code).strip()
            elif len(code) >= 3 and code[:3].isdigit() and code[:3] not in main_names:
                # Fallback if 3-digit parent isn't a standalone account
                main_names[code[:3]] = (
                    (acc.parent_id.name if acc.parent_id else acc.name) or code[:3]
                ).strip()

        # Fetch gapless fiscal-year entry numbers from complete_l10n_tr_books
        fy_numbers = root._tr_book_entry_numbers(fy_start, fy_end)
        period_moves = self.env["account.move"].search(
            [
                ("company_id", "in", companies.ids),
                ("state", "=", "posted"),
                ("date", ">=", self.date_from),
                ("date", "<=", self.date_to),
            ]
        )

        # Filter out zero-movement moves and sort strictly by legal book entry number
        ordered_moves = sorted(
            period_moves,
            key=lambda m: (fy_numbers.get(m.id, 0), m.date, m.id),
        )

        # Compute running lineNumber offset from prior months in the same fiscal year
        prior_moves = self.env["account.move"].search(
            [
                ("company_id", "in", companies.ids),
                ("state", "=", "posted"),
                ("date", ">=", fy_start),
                ("date", "<", self.date_from),
            ]
        )
        prior_line_count = 0
        for pmove in prior_moves:
            for ml in pmove.line_ids:
                if ml.display_type in ("line_section", "line_note"):
                    continue
                if round(abs(ml.debit), 2) > 0 or round(abs(ml.credit), 2) > 0:
                    prior_line_count += 1

        # Count gapless entry counter starting after prior non-empty entries in same FY
        prior_nonempty_entries = sum(
            1
            for pm in prior_moves
            if any(
                ml.display_type not in ("line_section", "line_note")
                and (round(abs(ml.debit), 2) > 0 or round(abs(ml.credit), 2) > 0)
                for ml in pm.line_ids
            )
        )

        entries: list[dict] = []
        line_cursor = prior_line_count
        entry_cursor = prior_nonempty_entries
        comp_currency = root.currency_id

        for move in ordered_moves:
            doc_type, doc_type_desc, doc_num, doc_date, pay_method = (
                move._tr_edefter_resolve_document_info()
            )
            entered_by = (
                (move.write_uid.name if move.write_uid else "")
                or (move.create_uid.name if move.create_uid else "")
                or self.env.user.name
                or "Admin"
            ).strip()
            if len(entered_by) < 2:
                entered_by = f"{entered_by}_"

            raw_lines = []
            for ml in move.line_ids.sorted(key=lambda rec: (rec.sequence, rec.id)):
                if ml.display_type in ("line_section", "line_note"):
                    continue
                debit = Decimal(str(ml.debit)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                credit = Decimal(str(ml.credit)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                if debit == Decimal("0.00") and credit == Decimal("0.00"):
                    continue
                if debit > Decimal("0.00") and credit > Decimal("0.00"):
                    parts = [("D", debit), ("C", credit)]
                elif debit > Decimal("0.00"):
                    parts = [("D", debit)]
                else:
                    parts = [("C", credit)]

                main_id, main_name, sub_id, sub_name = split_turkish_account_code(
                    ml.account_id.code, ml.account_id.name, main_names
                )
                if not main_id:
                    raise UserError(
                        self.env._(
                            "Account %(code)s (%(name)s) on move %(move)s does not start with a "
                            "3-digit Turkish Uniform Chart of Accounts code.",
                            code=ml.account_id.code or "",
                            name=ml.account_id.name or "",
                            move=move.display_name,
                        )
                    )

                orig_currency = ""
                orig_amount = Decimal("0.00")
                orig_rate = Decimal("0.00")
                if (
                    ml.currency_id
                    and ml.currency_id != comp_currency
                    and ml.amount_currency
                ):
                    orig_currency = ml.currency_id.name
                    orig_amount = Decimal(str(abs(ml.amount_currency))).quantize(
                        Decimal("0.01"), rounding=ROUND_HALF_UP
                    )
                    try_amt = max(debit, credit)
                    if orig_amount > Decimal("0.00"):
                        orig_rate = try_amt / orig_amount

                detail_comment = (ml.name or move.ref or move.name or "").strip()
                for dc, amt in parts:
                    raw_lines.append(
                        {
                            "account_main_id": main_id,
                            "account_main_name": main_name,
                            "account_sub_id": sub_id,
                            "account_sub_name": sub_name,
                            "amount": amt,
                            "dc": dc,
                            "posting_date": move.date.isoformat(),
                            "doc_type": doc_type or "",
                            "doc_type_desc": doc_type_desc or "",
                            "doc_number": doc_num or "",
                            "doc_date": doc_date.isoformat() if doc_date else "",
                            "payment_method": pay_method or "",
                            "comment": detail_comment,
                            "orig_currency": orig_currency,
                            "orig_amount": orig_amount,
                            "orig_rate": orig_rate,
                        }
                    )

            if not raw_lines:
                continue
            if len(raw_lines) < 2:
                raise UserError(
                    self.env._(
                        "Move %(move)s has fewer than 2 non-zero lines, violating GİB e-Defter "
                        "double-entry rules.",
                        move=move.display_name,
                    )
                )

            total_d = sum(
                (ln["amount"] for ln in raw_lines if ln["dc"] == "D"),
                Decimal("0.00"),
            )
            total_c = sum(
                (ln["amount"] for ln in raw_lines if ln["dc"] == "C"),
                Decimal("0.00"),
            )
            if total_d != total_c:
                raise UserError(
                    self.env._(
                        "Move %(move)s is unbalanced (Debit %(debit)s != Credit %(credit)s).",
                        move=move.display_name,
                        debit=total_d,
                        credit=total_c,
                    )
                )

            entry_cursor += 1
            entry_num_str = f"{entry_cursor:06d}"
            for ln in raw_lines:
                line_cursor += 1
                ln["line_number"] = line_cursor
                ln["entry_counter"] = entry_cursor
                ln["entry_number"] = entry_num_str

            entries.append(
                {
                    "move_id": move.id,
                    "entered_by": entered_by,
                    "entered_date": move.date.isoformat(),
                    "entry_number": entry_num_str,
                    "entry_counter": entry_cursor,
                    "comment": (move.ref or move.name or "").strip(),
                    "total_debit": total_d,
                    "total_credit": total_c,
                    "lines": raw_lines,
                }
            )

        if not entries and self.part_number == 0:
            raise UserError(
                self.env._(
                    "No posted journal entries with non-zero amounts found in %(period)s "
                    "for %(company)s. A full-month e-Defter (-Y-000000) requires at least "
                    "one entry.",
                    period=f"{self.year}/{self.month}",
                    company=root.display_name,
                )
            )

        return entries, line_cursor - prior_line_count

    def action_generate(self):
        """Generate Y, K, YB, KB, DR XMLs + ZIP package and validate offline."""
        for rec in self:
            if rec.state in IMMUTABLE_STATES:
                raise UserError(
                    self.env._("Validated or locked e-Defter packages cannot be regenerated.")
                )
            meta = rec._build_company_metadata()
            entries, period_lines = rec._collect_period_entries()

            y_fn = build_edefter_filename(meta["vkn"], meta["period_code"], "Y", meta["part_no"])
            k_fn = build_edefter_filename(meta["vkn"], meta["period_code"], "K", meta["part_no"])
            yb_fn = build_edefter_filename(meta["vkn"], meta["period_code"], "YB", meta["part_no"])
            kb_fn = build_edefter_filename(meta["vkn"], meta["period_code"], "KB", meta["part_no"])
            dr_fn = build_edefter_filename(meta["vkn"], meta["period_code"], "DR", meta["part_no"])

            y_bytes, y_sha = build_yevmiye_xml(meta, entries)
            k_bytes, k_sha = build_kebir_xml(meta, entries)
            tax_totals = compute_tax_detail_totals(entries)
            yb_bytes = build_berat_xml(
                meta,
                book_kind="journal",
                ledger_bytes=y_bytes,
                ledger_sha256_b64=y_sha,
                entry_count=len(entries),
                tax_totals=tax_totals,
                include_tax_detail=meta["include_tax_detail"],
            )
            kb_bytes = build_berat_xml(
                meta,
                book_kind="ledger",
                ledger_bytes=k_bytes,
                ledger_sha256_b64=k_sha,
                entry_count=len(entries),
                tax_totals=tax_totals,
                include_tax_detail=meta["include_tax_detail"],
            )
            main_summary = compute_main_account_summary(entries)
            dr_bytes = build_defter_raporu_xml(meta, main_summary)

            bundle_bytes = build_edefter_bundle_zip(
                [
                    (y_fn, y_bytes),
                    (k_fn, k_bytes),
                    (yb_fn, yb_bytes),
                    (kb_fn, kb_bytes),
                    (dr_fn, dr_bytes),
                ]
            )
            bundle_fn = f"{meta['vkn']}-{meta['period_code']}-edefter-{meta['part_no']:06d}.zip"

            # Offline XSD + Schematron validation on all 5 XMLs
            checks: list[str] = []
            all_ok = True
            for code, fname, payload in (
                ("Y", y_fn, y_bytes),
                ("K", k_fn, k_bytes),
                ("YB", yb_fn, yb_bytes),
                ("KB", kb_fn, kb_bytes),
                ("DR", dr_fn, dr_bytes),
            ):
                xsd_errs = validate_edefter_xml(payload, allow_unsigned=True)
                sch_errs = check_edefter_schematron(payload, code, fname)
                if xsd_errs or sch_errs:
                    all_ok = False
                    checks.append(f"[{code}] {fname}: FAILED")
                    for err in xsd_errs:
                        checks.append(f"  XSD: {err}")
                    for err in sch_errs:
                        checks.append(f"  SCH: {err}")
                else:
                    checks.append(f"[{code}] {fname}: PASS (XSD + Schematron)")

            total_debit = float(
                sum((e["total_debit"] for e in entries), Decimal("0.00"))
            )
            total_credit = float(
                sum((e["total_credit"] for e in entries), Decimal("0.00"))
            )

            summary_cmds = [(5, 0, 0)] + [
                (
                    0,
                    0,
                    {
                        "company_id": rec.company_id.id,
                        "account_main_id": item["main_id"],
                        "account_main_name": item["main_name"],
                        "debit_count": item["debit_count"],
                        "debit_total": float(item["debit_total"]),
                        "credit_count": item["credit_count"],
                        "credit_total": float(item["credit_total"]),
                    },
                )
                for item in main_summary
            ]

            rec.with_context(complete_tr_edefter_internal=True).write(
                {
                    "entry_count": len(entries),
                    "line_count": period_lines,
                    "account_count": len(main_summary),
                    "total_debit": total_debit,
                    "total_credit": total_credit,
                    "yevmiye_filename": y_fn,
                    "yevmiye_xml": BinaryBytes(y_bytes, filename=y_fn),
                    "yevmiye_sha256": y_sha,
                    "kebir_filename": k_fn,
                    "kebir_xml": BinaryBytes(k_bytes, filename=k_fn),
                    "kebir_sha256": k_sha,
                    "yevmiye_berat_filename": yb_fn,
                    "yevmiye_berat_xml": BinaryBytes(yb_bytes, filename=yb_fn),
                    "kebir_berat_filename": kb_fn,
                    "kebir_berat_xml": BinaryBytes(kb_bytes, filename=kb_fn),
                    "defter_raporu_filename": dr_fn,
                    "defter_raporu_xml": BinaryBytes(dr_bytes, filename=dr_fn),
                    "bundle_zip_filename": bundle_fn,
                    "bundle_zip": BinaryBytes(bundle_bytes, filename=bundle_fn),
                    "validation_ok": all_ok,
                    "validation_log": "\n".join(checks),
                    "summary_line_ids": summary_cmds,
                    "state": "generated",
                }
            )
        return True

    def action_validate(self):
        """Confirm an e-Defter package after verifying XSD and Schematron checks pass."""
        for rec in self:
            if rec.state != "generated":
                raise UserError(self.env._("Generate the e-Defter XML package before validating."))
            if not rec.validation_ok:
                raise UserError(
                    self.env._(
                        "Cannot validate e-Defter package while XSD or Schematron errors remain:\n"
                        "%(log)s",
                        log=rec.validation_log or "",
                    )
                )
            rec.with_context(complete_tr_edefter_internal=True).write({"state": "validated"})
        return True

    def action_lock_period(self):
        """Lock the validated e-Defter package and advance fiscalyear_lock_date if earlier."""
        if not self.env.user.has_group("account.group_account_manager"):
            raise UserError(
                self.env._("Only Accounting Managers can lock an e-Defter period.")
            )
        for rec in self:
            if rec.state != "validated":
                raise UserError(self.env._("Only validated e-Defter packages can be locked."))
            root = rec.company_id._tr_book_root()
            current_lock = root.fiscalyear_lock_date
            if not current_lock or current_lock < rec.date_to:
                root.write({"fiscalyear_lock_date": rec.date_to})
            rec.with_context(complete_tr_edefter_internal=True).write({"state": "locked"})
        return True

    def action_reset_draft(self):
        """Reset a generated or validated (not locked) package back to draft (Manager only)."""
        if not self.env.user.has_group("account.group_account_manager"):
            raise UserError(
                self.env._("Only Accounting Managers can reset an e-Defter package to draft.")
            )
        for rec in self:
            if rec.state == "locked":
                raise UserError(
                    self.env._("Locked e-Defter packages cannot be reset to draft.")
                )
            rec.with_context(complete_tr_edefter_internal=True).write({"state": "draft"})
        return True


class CompleteTrEdefterAccountSummary(models.Model):
    _name = "complete.tr.edefter.account.summary"
    _description = "e-Defter Main Account Movement Summary"
    _order = "account_main_id, id"

    edefter_id = fields.Many2one(
        "complete.tr.edefter",
        string="e-Defter Package",
        required=True,
        ondelete="cascade",
        index=True,
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        index=True,
    )
    currency_id = fields.Many2one(related="company_id.currency_id", readonly=True)
    account_main_id = fields.Char(string="Main Account Code", required=True)
    account_main_name = fields.Char(string="Main Account Name", required=True)
    debit_count = fields.Integer(string="Debit Lines")
    debit_total = fields.Monetary(string="Debit Total")
    credit_count = fields.Integer(string="Credit Lines")
    credit_total = fields.Monetary(string="Credit Total")
