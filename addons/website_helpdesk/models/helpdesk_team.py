# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, time, timedelta

from odoo import api, fields, models
from odoo.exceptions import ValidationError

TEAM_MODEL_NAME = "helpdesk.team"
BASE_FORM_XMLID = "website_helpdesk.ticket_submit_form"
DATE_WINDOW_DAYS = {
    "7days": 7,
    "30days": 30,
    "365days": 365,
}


class HelpdeskTeamPortal(models.Model):
    _name = TEAM_MODEL_NAME
    _inherit = [
        TEAM_MODEL_NAME,
        "website.published.mixin",
        "website.seo.metadata",
        "image.mixin",
    ]

    def _default_team_website(self):
        comp = self.env.company
        site = self.env["website"].search([("company_id", "=", comp.id)], order="id asc", limit=1)
        return site or self.env["website"].search([], order="id asc", limit=1)

    feature_form_url = fields.Char(
        string="Submission Form Link",
        compute="_compute_feature_form_url",
        readonly=True,
    )
    website_id = fields.Many2one(
        comodel_name="website",
        string="Website",
        default=_default_team_website,
        domain="[('company_id', '=', company_id)]",
        ondelete="set null",
    )
    website_menu_id = fields.Many2one(
        comodel_name="website.menu",
        string="Website Navigation Entry",
        copy=False,
        ondelete="set null",
    )
    website_form_view_id = fields.Many2one(
        comodel_name="ir.ui.view",
        string="Dedicated Submission View",
        copy=False,
        ondelete="set null",
    )
    show_knowledge_base = fields.Boolean(
        string="Display Help Center",
        compute="_compute_show_knowledge_base",
    )

    def _get_knowledge_base_fields(self) -> list[str]:
        """Return team boolean visibility fields that enable the public Help Center."""
        return []

    @api.depends("use_website_helpdesk_form")
    def _compute_show_knowledge_base(self):
        flag_names = self._get_knowledge_base_fields()
        for record in self:
            record.show_knowledge_base = bool(
                record.use_website_helpdesk_form and any(record[fname] for fname in flag_names)
            )

    def _compute_website_url(self):
        super()._compute_website_url()
        slug_fn = self.env["ir.http"]._slug
        for record in self:
            if record.id:
                record.website_url = f"/helpdesk/{slug_fn(record)}"
            else:
                record.website_url = "/helpdesk"

    @api.depends("use_website_helpdesk_form", "name", "website_id")
    def _compute_feature_form_url(self):
        slug_fn = self.env["ir.http"]._slug
        for record in self:
            if record.use_website_helpdesk_form and record.id and record.name:
                host = record.get_base_url().rstrip("/")
                record.feature_form_url = f"{host}/helpdesk/{slug_fn(record)}"
            else:
                record.feature_form_url = ""

    def get_base_url(self):
        self.ensure_one()
        if self.website_id and self.website_id.domain:
            return self.website_id.get_base_url()
        return super().get_base_url()

    def get_knowledge_base_url(self) -> str:
        self.ensure_one()
        return f"{self.website_url}/knowledgebase"

    @api.constrains("use_website_helpdesk_form", "website_id", "company_id")
    def _check_website_company_match(self):
        for record in self:
            if (
                record.use_website_helpdesk_form
                and record.website_id
                and record.company_id
                and record.website_id.company_id != record.company_id
            ):
                raise ValidationError(
                    self.env._(
                        "The selected website (%s) must belong to the same company as team %s.",
                        record.website_id.name,
                        record.name,
                    )
                )

    @api.onchange(
        "use_website_helpdesk_form",
        "use_website_helpdesk_knowledge",
        "use_website_helpdesk_forum",
        "use_website_helpdesk_slides",
    )
    def _onchange_use_website_helpdesk(self):
        for record in self:
            any_enabled = any(
                (
                    record.use_website_helpdesk_form,
                    record.use_website_helpdesk_knowledge,
                    record.use_website_helpdesk_forum,
                    record.use_website_helpdesk_slides,
                )
            )
            if not any_enabled:
                record.is_published = False
            elif record.use_website_helpdesk_form:
                record.is_published = True

    def _ensure_website_assigned(self):
        site_env = self.env["website"].sudo()
        for record in self:
            if record.use_website_helpdesk_form and not record.website_id:
                site = site_env.search(
                    [("company_id", "=", record.company_id.id)], order="id asc", limit=1
                )
                if site:
                    record.website_id = site

    def _ensure_submit_form_view(self):
        base_tpl = self.env.ref(BASE_FORM_XMLID, raise_if_not_found=False)
        if not base_tpl:
            return
        imd_env = self.env["ir.model.data"].sudo()
        for record in self.sudo():
            if not record.use_website_helpdesk_form or record.website_form_view_id:
                continue
            view_xml_name = f"team_form_{record.id}"
            full_key = f"website_helpdesk.{view_xml_name}"
            existing = self.env["ir.ui.view"].sudo().search([("key", "=", full_key)], limit=1)
            if not existing:
                cloned = base_tpl.sudo().copy(
                    {
                        "name": f"Helpdesk Ticket Form - {record.name}",
                        "key": full_key,
                        "website_id": False,
                    }
                )
                imd_env.create(
                    {
                        "module": "website_helpdesk",
                        "name": view_xml_name,
                        "model": "ir.ui.view",
                        "res_id": cloned.id,
                        "noupdate": True,
                    }
                )
                existing = cloned
            super(HelpdeskTeamPortal, record).write({"website_form_view_id": existing.id})

    def _ensure_website_menu(self):
        menu_env = self.env["website.menu"].sudo()
        self._ensure_website_assigned()
        for record in self.sudo():
            site = record.website_id
            if not record.use_website_helpdesk_form or not site:
                continue
            if record.website_menu_id and record.website_menu_id.website_id == site:
                continue
            shared_menu = menu_env.search(
                [("website_id", "=", site.id), ("url", "=", "/helpdesk")],
                order="id asc",
                limit=1,
            )
            if not shared_menu:
                shared_menu = menu_env.create(
                    {
                        "name": self.env._("Help"),
                        "url": "/helpdesk",
                        "parent_id": site.menu_id.id,
                        "website_id": site.id,
                        "sequence": 50,
                    }
                )
            super(HelpdeskTeamPortal, record).write({"website_menu_id": shared_menu.id})

    def _unlink_unused_menus(self, candidate_menus=None):
        menus = candidate_menus if candidate_menus is not None else self.mapped("website_menu_id")
        team_env = self.env[TEAM_MODEL_NAME].sudo()
        for menu in menus.sudo().exists():
            still_linked = team_env.search_count(
                [
                    ("active", "=", True),
                    ("website_menu_id", "=", menu.id),
                    ("use_website_helpdesk_form", "=", True),
                ]
            )
            if not still_linked:
                menu.unlink()

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        for entry in vals_list:
            row = dict(entry)
            if row.get("use_website_helpdesk_form") and "is_published" not in row:
                row["is_published"] = True
            if row.get("active") is False:
                row["is_published"] = False
            prepared.append(row)
        teams = super().create(prepared)
        web_teams = teams.filtered("use_website_helpdesk_form")
        if web_teams:
            web_teams._ensure_submit_form_view()
            web_teams._ensure_website_menu()
        return teams

    def write(self, vals):
        old_menus = self.sudo().mapped("website_menu_id")
        updated = dict(vals)
        if updated.get("active") is False:
            updated["is_published"] = False
        if updated.get("use_website_helpdesk_form") is False:
            updated["website_menu_id"] = False
            updated.setdefault("is_published", False)
        ok = super().write(updated)
        if "use_website_helpdesk_form" in updated or "website_id" in updated or "active" in updated:
            enabled = self.filtered("use_website_helpdesk_form")
            if enabled:
                enabled._ensure_submit_form_view()
                enabled._ensure_website_menu()
            self._unlink_unused_menus(old_menus)
        return ok

    def unlink(self):
        old_menus = self.sudo().mapped("website_menu_id")
        res = super().unlink()
        self._unlink_unused_menus(old_menus)
        return res

    def _helpcenter_filter_types(self) -> dict[str, str]:
        """Return mapping {search_type_key: human_label} for enabled self-service channels."""
        return {}

    def _helpcenter_filter_tags(self, search_type=None) -> list[str]:
        """Return lowercase tag labels drawn from enabled self-service sources."""
        return []

    @api.model
    def _helpcenter_date_from_search(self, date_key: str | None):
        days = DATE_WINDOW_DAYS.get(date_key or "")
        if not days:
            return False
        cutoff_day = fields.Date.context_today(self) - timedelta(days=days)
        return datetime.combine(cutoff_day, time.min)

    def _get_search_options(self, searches: dict) -> dict:
        self.ensure_one()
        opts = {
            "displayDescription": True,
            "displayDetail": True,
            "displayExtraDetail": True,
            "displayExtraLink": True,
            "displayImage": True,
            "allowFuzzy": True,
            "helpdesk": self.id,
        }
        max_dt = self._helpcenter_date_from_search(searches.get("date"))
        if max_dt:
            opts["max_date"] = max_dt
        if searches.get("tag"):
            opts["tag"] = searches["tag"]
        return opts

    def open_website_url(self):
        self.ensure_one()
        target = self.get_knowledge_base_url() if self.show_knowledge_base else self.website_url
        return self.env["website"].get_client_action(target)
