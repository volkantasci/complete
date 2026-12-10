# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import _, api, fields, models
from odoo.exceptions import AccessError


class DocumentWebsiteLink(models.Model):
    _inherit = "documents.document"

    website_id = fields.Many2one(
        comodel_name="website",
        string="Website",
        compute="_compute_website_id",
        store=True,
        readonly=False,
        ondelete="set null",
        domain=lambda self: [("company_id", "in", [False, *self.env.companies.ids])],
    )

    @api.depends("company_id")
    def _compute_website_id(self):
        Website = self.env["website"].sudo()
        by_company = {}
        for site in Website.search([], order="sequence asc, id asc"):
            by_company.setdefault(site.company_id.id, site)
        fallback_site = by_company.get(self.env.company.id) or next(
            iter(by_company.values()), Website
        )
        for doc in self:
            target_company = doc.company_id or self.env.company
            current = doc.website_id.sudo()
            if current and (not current.company_id or current.company_id.id == target_company.id):
                continue
            doc.website_id = by_company.get(target_company.id) or (
                fallback_site if not doc.company_id else False
            )

    @api.depends("access_token", "website_id", "website_id.domain", "company_id")
    def _calc_access_url(self):
        return super()._calc_access_url()

    def get_base_url(self):
        self.ensure_one()
        site = self.website_id.sudo()
        if site and site.domain:
            return site.get_base_url()
        return super().get_base_url()

    def _update_company(self, company_id):
        updated = super()._update_company(company_id)
        targets = updated if isinstance(updated, models.BaseModel) else self
        all_nodes = (
            targets.with_context(active_test=False).sudo().search([("id", "child_of", targets.ids)])
            if targets
            else targets
        )
        if all_nodes:
            all_nodes._compute_website_id()
        return updated

    def _check_website_id(self):
        if self.env.su:
            return
        allowed_companies = set(self.env.companies.ids)
        rejected = self.env["documents.document"]
        for doc in self:
            site = doc.website_id.sudo()
            if not site or not site.company_id:
                continue
            site_cid = site.company_id.id
            doc_cid = doc.company_id.id
            if site_cid != doc_cid and site_cid not in allowed_companies:
                rejected |= doc
        if rejected:
            labels = ", ".join(rejected.mapped(lambda rec: rec.name or f"#{rec.id}"))
            raise AccessError(
                _(
                    "Cannot link documents to a website outside the document's company "
                    "or your active companies: %s.",
                    labels,
                )
            )

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._check_website_id()
        return records

    def write(self, vals):
        res = super().write(vals)
        if "website_id" in vals or "company_id" in vals:
            self._check_website_id()
        return res

    @api.model
    def _serialize_document_card(self, rec):
        card = super()._serialize_document_card(rec)
        site = rec.website_id.sudo()
        card["website_id"] = site.id or False
        card["website_name"] = site.name or ""
        return card

    @api.model
    def get_website_column_metadata(self):
        is_internal = not self.env.user.share
        multi_website = self.env.user.has_group("website.group_multi_website")
        websites = []
        if is_internal and multi_website:
            sites = (
                self.env["website"]
                .sudo()
                .search(
                    [("company_id", "in", [False, *self.env.companies.ids])],
                    order="sequence asc, name asc, id asc",
                )
            )
            websites = [
                {
                    "id": s.id,
                    "name": s.name,
                    "company_id": s.company_id.id or False,
                }
                for s in sites
            ]
        return {
            "is_internal": is_internal,
            "multi_website": multi_website,
            "websites": websites,
        }
