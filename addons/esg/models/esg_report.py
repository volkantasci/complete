# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json
import re
from collections import defaultdict

from lxml import html as lxml_html
from markupsafe import Markup, escape
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.misc import format_date

PLACEHOLDER_RE = re.compile(r"\{\{\s*([A-Za-z0-9_.\-]+)\s*\}\}")
ASSET_ACCOUNT_TYPES = (
    "asset_receivable",
    "asset_cash",
    "asset_current",
    "asset_non_current",
    "asset_prepayments",
    "asset_fixed",
)


class EsgReport(models.Model,):
    _name = "esg.report"
    _description = "ESG Disclosure Report"
    _order = "id desc"

    report_type = fields.Selection(
        selection=[
            ("vsme_basic", "VSME Basic"),
            ("vsme_advanced", "VSME Comprehensive"),
            ("csrd", "CSRD"),
        ],
        string="Report Type",
        required=True,
        default="vsme_basic",
    )
    color = fields.Integer(string="Color Index", compute="_compute_color")
    knowledge_article_id = (fields.Many2one(
        "knowledge.article",
        string="Knowledge Article",
        required=True,
        ondelete="cascade",
        copy=False,
    ))
    title = fields.Char(string="Title", required=True)
    start_date = fields.Date(
        string="Start Date",
        compute="_compute_dates",
        store=True,
        readonly=False,
        required=True,
        default=lambda self: self._default_start_date(),
    )
    end_date = fields.Date(
        string="End Date",
        compute="_compute_dates",
        store=True,
        readonly=False,
        required=True,
        default=lambda self: self._default_end_date(),
    )
    responsible_user_ids = fields.Many2many(
        "res.users",
        relation="esg_report_responsible_user_rel",
        column1="report_id",
        column2="user_id",
        string="Responsibles",
    )
    status = fields.Selection(
        selection=[("draft", "Draft"), ("done", "Done")],
        string="Status",
        default="draft",
        required=True,
    )
    company_id = fields.Many2one(
        "res.company", string="Company", required=True, default=lambda self: self.env.company
    )
    nace_id = fields.Many2one("esg.nace", string="NACE Code")
    base_year = fields.Integer(string="Base Year")

    def _default_fiscal_year_date(self, field_name):
        company = self.env.company
        fiscal = company.compute_fiscalyear_dates(fields.Date.context_today(self))
        return fiscal.get(field_name)

    @api.model
    def _default_start_date(self):
        return self._default_fiscal_year_date("date_from")

    @api.model
    def _default_end_date(self):
        return self._default_fiscal_year_date("date_to")

    @api.depends("company_id")
    def _compute_dates(self):
        for report in self:
            if report.start_date and report.end_date:
                continue
            company = report.company_id or self.env.company
            fiscal = company.compute_fiscalyear_dates(fields.Date.context_today(report))
            report.start_date = report.start_date or fiscal.get("date_from")
            report.end_date = report.end_date or fiscal.get("date_to")

    @api.depends("report_type")
    def _compute_color(self):
        palette = {"vsme_basic": 4, "vsme_advanced": 5, "csrd": 3}
        for report in self:
            report.color = palette.get(report.report_type, 4)

    @api.constrains("base_year")
    def _check_base_year(self):
        for report in self:
            if report.base_year is not False and not 1000 <= report.base_year <= 9999:
                raise ValidationError(
                    self.env._("The base year must be a four-digit year between 1000 and 9999.")
                )

    def _get_template_for_report_type(self, report_type):
        if report_type in ("vsme_basic", "vsme_advanced"):
            return self.env.ref("esg.esg_vsme_report_template")
        return self.env.ref("esg.esg_csrd_report_template")

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        for vals in vals_list:
            vals = dict(vals)
            report_type = vals.get("report_type") or "vsme_basic"
            title = vals.get("title") or self.env._("ESG Disclosure Report")
            vals.setdefault("title", title)
            if not vals.get("start_date") or not vals.get("end_date"):
                company = (
                    self.env["res.company"].browse(vals.get("company_id"))
                    if vals.get("company_id")
                    else self.env.company
                )
                fiscal = company.compute_fiscalyear_dates(fields.Date.context_today(self))
                vals.setdefault("start_date", fiscal.get("date_from"))
                vals.setdefault("end_date", fiscal.get("date_to"))
            if not vals.get("knowledge_article_id"):
                template = self._get_template_for_report_type(report_type)
                article = self.env["knowledge.article"]._instantiate_template_subtree(
                    template.sudo(),
                    include_optional=(report_type == "vsme_advanced"),
                )
                article.sudo().with_context(
                    knowledge_bypass_lock=True, knowledge_skip_edition_tracking=True
                ).write({"name": title})
                vals["knowledge_article_id"] = article.id
            prepared.append(vals)
        reports = super().create(prepared)
        reports._sync_responsible_users()
        return reports

    def write(self, vals):
        result = super().write(vals)
        if "title" in vals:
            for report in self:
                if report.knowledge_article_id:
                    report.knowledge_article_id.sudo().with_context(
                        knowledge_bypass_lock=True, knowledge_skip_edition_tracking=True
                    ).write({"name": report.title})
        if "responsible_user_ids" in vals or "knowledge_article_id" in vals:
            self._sync_responsible_users()
        return result

    def _sync_responsible_users(self):
        Member = self.env["knowledge.article.member"].sudo()
        for report in self:
            article = report.knowledge_article_id
            if not article:
                continue
            partners = report.responsible_user_ids.mapped("partner_id")
            if not partners:
                continue
            existing = article.sudo().article_member_ids.filtered(
                lambda member: member.permission == "write"
            ).mapped("partner_id")
            new_partners = partners - existing
            if not new_partners:
                continue
            try:
                article.invite_members(new_partners, "write")
            except (UserError, ValidationError):
                pass
            missing = new_partners - article.sudo().article_member_ids.mapped("partner_id")
            for partner in missing:
                Member.create(
                    {
                        "article_id": article.id,
                        "partner_id": partner.id,
                        "permission": "write",
                    }
                )

    def _get_report_period(self):
        self.ensure_one()
        company = self.company_id or self.env.company
        today = fields.Date.context_today(self)
        fiscal = company.compute_fiscalyear_dates(today)
        start = self.start_date or fiscal.get("date_from")
        end = self.end_date or fiscal.get("date_to")
        return start, end

    def _get_turnover_and_balance(self, company, start, end):
        env_co = self.env(context={**self.env.context, "allowed_company_ids": [company.id]})
        move_lines = env_co["account.move.line"].sudo()
        income_lines = move_lines.search(
            [
                ("company_id", "=", company.id),
                ("parent_state", "=", ("posted")),
                ("date", ">=", start),
                ("date", "<=", end),
                ("account_id.account_type", "in", ("income", "income_other")),
            ]
        )
        turnover = sum(-(line.balance or 0.0) for line in income_lines)
        asset_lines = move_lines.search(
            [
                ("company_id", "=", company.id),
                ("parent_state", "=", ("posted")),
                ("date", "<=", end),
                ("account_id.account_type", "in", ASSET_ACCOUNT_TYPES),
            ]
        )
        balance_total = sum(line.balance or 0.0 for line in asset_lines)
        return turnover, balance_total

    def _get_payment_metrics(self, company, start, end):
        env_co = self.env(context={**self.env.context, "allowed_company_ids": [company.id]})
        bills = env_co["account.move"].sudo().search(
            [
                ("company_id", "=", company.id),
                ("move_type", "=", "in_invoice"),
                ("state", "=", "posted"),
                ("date", ">=", start),
                ("date", "<=", end),
            ]
        )
        line_model = env_co["account.move.line"].sudo()
        paid_count = 0
        on_time_count = 0
        days_total = 0.0
        for bill in bills:
            payable_lines = bill.line_ids.filtered(
                lambda line: line.account_id.account_type == "liability_payable"
            )
            counterparts = line_model.browse()
            for line in payable_lines:
                counterparts |= line.matched_debit_ids.mapped("debit_move_id")
                counterparts |= line.matched_credit_ids.mapped("credit_move_id")
            counterparts = counterparts.filtered(
                lambda line, bill=bill: (
                    line.move_id.id != bill.id and line.parent_state == "posted"
                )
            )
            if not counterparts:
                continue
            payment_date = max(counterparts.mapped("date"))
            base_date = bill.invoice_date or bill.date
            due_date = bill.invoice_date_due or base_date
            days = (payment_date - base_date).days if base_date else 0
            paid_count += 1
            days_total += days
            if due_date and payment_date <= due_date:
                on_time_count += 1
        if not paid_count:
            return 0.0, 0.0
        return round(on_time_count / paid_count * 100.0, 2), round(days_total / paid_count, 2)

    def _get_emission_metrics(self, company, start, end):
        self.env.flush_all()
        rows = self.env["esg.carbon.emission.report"].sudo().search(
            [
                ("company_id", "=", company.id),
                ("date", ">=", start),
                ("date", "<=", end),
            ]
        )
        totals = {
            "total": 0.0,
            "direct": 0.0,
            "indirect": 0.0,
            "indirect_others": 0.0,
        }
        for row in rows:
            tonnes = (row.esg_emissions_value or 0.0) / 1000.0
            totals["total"] += tonnes
            if row.scope in ("direct", "indirect", "indirect_others"):
                totals[row.scope] += tonnes
        return totals

    def _get_top_market_regions(self, company, start, end):
        env_co = self.env(context={**self.env.context, "allowed_company_ids": [company.id]})
        lines = env_co["account.move.line"].sudo().search(
            [
                ("company_id", "=", company.id),
                ("parent_state", "=", ("posted")),
                ("date", ">=", start),
                ("date", "<=", end),
                ("account_id.account_type", "in", ("income", "income_other")),
                ("move_id.move_type", "in", ("out_invoice", "out_refund")),
            ]
        )
        by_region = defaultdict(float)
        for line in lines:
            region = (
                line.partner_id.country_id.name
                if line.partner_id and line.partner_id.country_id
                else self.env._("Unspecified")
            )
            by_region[region] += -(line.balance or 0.0)
        ranked = sorted(by_region.items(), key=lambda item: item[1], reverse=True)[:5]
        total = sum(amount for _region, amount in ranked) or 0.0
        rows = []
        for region, amount in ranked:
            share = (amount / total * 100.0) if total else 0.0
            rows.append((region, amount, share))
        if not rows:
            return Markup(
                "<table class='o_esg_market_table'><tbody><tr><td>{}</td></tr></tbody></table>"
            ).format(self.env._("No customer invoices in the reporting period."))
        chunks = [
            "<table class='o_esg_market_table'><thead><tr>",
            "<th>Region</th><th>Revenue</th><th>Share</th>",
            "</tr></thead><tbody>",
        ]
        for region, amount, share in rows:
            chunks.append(
                "<tr><td>{}</td><td>{}</td><td>{:.2f}%</td></tr>".format(
                    escape(region), f"{amount:,.2f}", share
                )
            )
        chunks.append("</tbody></table>")
        return Markup("".join(chunks))

    def _get_actions_table(self, actions):
        if not actions:
            return Markup("")
        chunks = [
            "<table class='o_esg_actions_table'><thead><tr>",
            "<th>Action</th><th>Metric</th><th>ESRS</th><th>Baseline</th>",
            "<th>Current</th><th>Target</th><th>Reached</th><th>Responsible</th>",
            "</tr></thead><tbody>",
        ]
        for action in actions:
            chunks.append(
                "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td>"
                "<td>{}</td><td>{}</td><td>{}</td></tr>".format(
                    escape(action.name or ""),
                    escape(action.metric_id.name or ""),
                    escape(action.esrs_id.code or ""),
                    f"{action.baseline_value or 0.0:,.2f}",
                    f"{action.current_value or 0.0:,.2f}",
                    f"{action.target_value or 0.0:,.2f}",
                    self.env._("Yes") if action.is_reached else self.env._("No"),
                    escape(action.responsible_user_id.name or ""),
                )
            )
        chunks.append("</tbody></table>")
        return Markup("".join(chunks))

    def _get_esg_action_attachments(self, actions,):
        Attachment = self.env["ir.attachment"].sudo()
        attachments = Attachment
        if actions:
            attachments |= Attachment.search(
                [("res_model", "=", "esg.action"), ("res_id", "in", actions.ids)]
            )
            messages = self.env["mail.message"].sudo().search(
                [("model", "=", "esg.action"), ("res_id", "in", actions.ids)]
            )
            if messages:
                attachments |= Attachment.search(
                    [("res_model", "=", "mail.message"), ("res_id", "in", messages.ids)]
                )
        return attachments

    def _get_knowledge_report_actions_data(self,):
        self.ensure_one()
        actions = self.env["esg.action"].sudo().search(
            [
                "|",
                ("company_id", "=", (self.company_id.id)),
                ("company_id", "=", False),
            ]
        )
        return self._get_actions_table(actions)

    def _get_knowledge_report_data(self,):
        self.ensure_one()
        start, end = self._get_report_period()
        company = self.company_id or self.env.company
        turnover, balance_total = self._get_turnover_and_balance(company, start, end)
        on_time_pct, average_days = self._get_payment_metrics(company, start, end)
        emissions = self._get_emission_metrics(company, start, end)
        ghg_total = round(emissions["total"], 2)
        ghg_intensity = round(ghg_total / (turnover / 1_000_000.0), 2) if turnover else 0.0
        market_regions_html = self._get_top_market_regions(company, start, end)
        actions = self.env["esg.action"].sudo().search(
            ["|", ("company_id", "=", company.id), ("company_id", "=", False)]
        )
        actions_html = self._get_actions_table(actions)
        logo = company.logo
        logo_uri = ""
        if logo:
            logo_text = logo.decode() if isinstance(logo, bytes) else logo
            logo_uri = f"data:image/png;base64,{logo_text}"
        report_type_labels = {
            "vsme_basic": self.env._("VSME Basic"),
            "vsme_advanced": self.env._("VSME Comprehensive"),
            "csrd": self.env._("CSRD"),
        }
        period_label = "{} - {}".format(
            format_date(self.env, start) if start else "",
            format_date(self.env, end) if end else "",
        )
        data = {
            "report_title": self.title or "",
            "report_type": self.report_type or "",
            "report_type_label": report_type_labels.get(self.report_type, ""),
            "company_name": company.name or "",
            "company_street": company.street or "",
            "company_city": company.city or "",
            "company_zip": company.zip or "",
            "company_state": company.state_id.name if company.state_id else "",
            "company_country": company.country_id.name if company.country_id else "",
            "company_vat": company.vat or "",
            "company_registry": getattr(company.partner_id, "company_registry", "") or "",
            "company_email": company.email or "",
            "company_phone": company.phone or "",
            "company_website": company.website or "",
            "company_currency": company.currency_id.name or "",
            "company_logo": Markup(f"<img src='{logo_uri}' style='max-height:70px;'/>")
            if logo_uri
            else Markup(""),
            "company_logo_uri": logo_uri,
            "fiscal_period": period_label,
            "period_start": start.isoformat() if start else "",
            "period_end": end.isoformat() if end else "",
            "report_start_date": start.isoformat() if start else "",
            "report_end_date": end.isoformat() if end else "",
            "start_date": start.isoformat() if start else "",
            "end_date": end.isoformat() if end else "",
            "report_year": str(end.year if end else ""),
            "base_year": str(self.base_year or ""),
            "nace_code": (self.nace_id.code or "") if self.nace_id else "",
            "nace_name": (self.nace_id.name or "") if self.nace_id else "",
            "responsible_users": ", ".join(self.responsible_user_ids.mapped("name")),
            "net_turnover": f"{turnover:,.2f}",
            "turnover": f"{turnover:,.2f}",
            "revenue": f"{turnover:,.2f}",
            "balance_sheet_total": f"{balance_total:,.2f}",
            "total_assets": f"{balance_total:,.2f}",
            "payment_terms_on_time_percentage": f"{on_time_pct:.2f}%",
            "payment_terms_on_time_rate": f"{on_time_pct:.2f}%",
            "on_time_payment_percentage": f"{on_time_pct:.2f}%",
            "average_payment_days": f"{average_days:.2f}",
            "average_days_to_pay": f"{average_days:.2f}",
            "payment_terms_average_days": f"{average_days:.2f}",
            "ghg_total": f"{ghg_total:,.2f} tCO2e",
            "ghg_total_emissions": f"{ghg_total:,.2f} tCO2e",
            "total_ghg_emissions": f"{ghg_total:,.2f} tCO2e",
            "ghg_total_tco2e": f"{ghg_total:,.2f}",
            "ghg_scope_1": f"{round(emissions['direct'], 2):,.2f} tCO2e",
            "ghg_scope_2": f"{round(emissions['indirect'], 2):,.2f} tCO2e",
            "ghg_scope_3": f"{round(emissions['indirect_others'], 2):,.2f} tCO2e",
            "ghg_intensity": f"{ghg_intensity:,.2f} tCO2e / M turnover",
            "emissions_intensity": f"{ghg_intensity:,.2f} tCO2e / M turnover",
            "top_5_market_regions": market_regions_html,
            "top_market_regions": market_regions_html,
            "market_regions_table": market_regions_html,
            "csrd_actions_table": actions_html,
            "esg_actions_table": actions_html,
            "actions_table": actions_html,
            "global_actions_table": actions_html,
            "workforce_table": Markup(""),
            "workforce_total": "",
            "headcount": "",
            "pay_gap": "",
            "gender_pay_gap": "",
            "pay_gap_table": Markup(""),
            "management_gender_table": Markup(""),
            "contract_type_table": Markup(""),
            "country_table": Markup(""),
            "department_table": Markup(""),
            "report_start": start.isoformat() if start else "",
            "report_end": end.isoformat() if end else "",
            "fiscal_year_start": start.isoformat() if start else "",
            "fiscal_year_end": end.isoformat() if end else "",
            "payment_terms_on_time": f"{on_time_pct:.2f}%",
            "payment_terms_on_time_percent": f"{on_time_pct:.2f}%",
            "payment_terms_on_time_pct": f"{on_time_pct:.2f}%",
            "payment_terms_average_delay": f"{average_days:.2f}",
            "net_turnover_amount": f"{turnover:,.2f}",
            "turnover_value": f"{turnover:,.2f}",
            "balance_sheet_total_value": f"{balance_total:,.2f}",
            "total_assets_value": f"{balance_total:,.2f}",
            "ghg_total_tonnes": f"{ghg_total:,.2f}",
            "total_emissions": f"{ghg_total:,.2f} tCO2e",
            "ghg_intensity_value": f"{ghg_intensity:,.2f}",
            "top_5_markets": market_regions_html,
            "top_5_market_regions_table": market_regions_html,
            "csrd_global_actions_table": actions_html,
            "csrd_global_actions": actions_html,
            "global_actions": actions_html,
            "esg_action_table": actions_html,
            "hr_workforce_table": Markup(""),
            "hr_pay_gap_table": Markup(""),
            "hr_management_gender_table": Markup(""),
        }
        hr_method = getattr(self, "_get_knowledge_report_hr_data", None)
        if callable(hr_method):
            for args in ((), (True,), (False,)):
                try:
                    hr_data = hr_method(*args)
                except TypeError:
                    continue
                if not isinstance(hr_data, dict):
                    continue
                for key, value in hr_data.items():
                    current = data.get(key)
                    if (
                        key not in data
                        or current is None
                        or current == ""
                        or (hasattr(current, "__html__") and not str(current))
                    ):
                        data[key] = value
        return data

    def _substitute_placeholders(self, body, data):
        if not body:
            return Markup("")

        def replace(match):
            key = match.group(1)
            value = data.get(key, "")
            if hasattr(value, "__html__"):
                return str(value)
            return str(escape("" if value is None else value))

        rendered = PLACEHOLDER_RE.sub(replace, body)
        return Markup(rendered)

    def action_set_to_draft(self,):
        self.write({"status": "draft"})
        return True

    def action_set_to_done(self):
        self.write({"status": "done"})
        return True

    def action_edit_esg_report(self,):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "knowledge.knowledge_article_action_form"
        )
        action["res_id"] = self.knowledge_article_id.id
        return action

    def action_open_knowledge_report_article(self,):
        return self.action_edit_esg_report()

    def action_esg_report_pdf(self,):
        self.ensure_one()
        return {
            "type": "ir.actions.act_url",
            "url": f"/esg/article/{self.knowledge_article_id.id}/esg_report",
            "target": "new",
        }

    def action_update_materiality(self,):
        for report in self:
            if report.report_type != "csrd":
                raise UserError(
                    self.env._("Materiality sections can only be updated on CSRD reports.")
                )
            metrics = self.env["esg.metric"].sudo().search(
                ["|", ("company_id", "=", report.company_id.id), ("company_id", "=", False)]
            )
            open_sections = set()
            for metric in metrics:
                if metric.materiality_type and metric.materiality_type != "non_material":
                    code = (metric.esrs_id.code or metric.esrs_code or "").upper()
                    if code:
                        open_sections.add(code.split("-")[0])
            articles = self.env["knowledge.article"].sudo().search(
                [("id", "child_of", report.knowledge_article_id.id)]
            )
            section_codes = {"E1", "E2", "E3", "E4", "E5", "S1", "S2", "S3", "S4", "G1"}
            for article in articles:
                body = article.body
                if not body or "data-esg-section" not in body:
                    continue
                try:
                    doc = lxml_html.fromstring(f"<div>{body}</div>")
                except Exception:
                    continue
                changed = False
                for element in doc.xpath("//*[@data-esg-section]"):
                    section = (element.attrib.get("data-esg-section") or "").upper()
                    is_open = section in open_sections if section in section_codes else True
                    if element.attrib.get("data-esg-material") != ("true" if is_open else "false"):
                        element.attrib["data-esg-material"] = "true" if is_open else "false"
                        changed = True
                    raw_props = element.attrib.get("data-embedded-props")
                    if raw_props:
                        try:
                            props = json.loads(raw_props)
                        except Exception:
                            props = {}
                        if isinstance(props, dict):
                            new_props = {**props, "isOpen": bool(is_open)}
                            if new_props != props:
                                element.attrib["data-embedded-props"] = json.dumps(new_props)
                                changed = True
                if changed:
                    new_body = "".join(
                        lxml_html.tostring(child, encoding="unicode") for child in doc
                    )
                    article.sudo().with_context(
                        knowledge_bypass_lock=True,
                        knowledge_skip_edition_tracking=True,
                        tracking_disable=True,
                    ).write({"body": new_body})
        return True
