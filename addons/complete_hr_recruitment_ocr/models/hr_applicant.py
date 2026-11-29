# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Candidate CV / resume OCR digitization on hr.applicant."""

from __future__ import annotations

from typing import Any

from markupsafe import Markup, escape
from odoo import Command, _, models


class HrApplicant(models.Model):
    _name = "hr.applicant"
    _inherit = ["hr.applicant", "complete.ocr.mixin"]

    def _ocr_doc_type(self) -> str:
        return "applicant"

    def _ocr_can_digitize(self) -> bool:
        self.ensure_one()
        return bool(self.active)

    def _ocr_build_notes_html(self, result: dict[str, Any]) -> Markup:
        blocks: list[Markup] = [Markup("<h4>%s</h4>") % escape(_("Parsed CV Summary (OCR)"))]

        summary = (self._ocr_selected(result, "summary") or "").strip()
        if summary:
            blocks.append(Markup("<p>%s</p>") % escape(summary))

        meta: list[str] = []
        location = (self._ocr_selected(result, "location") or "").strip()
        if location:
            meta.append(f"{_('Location')}: {location}")
        exp_years = self._ocr_selected(result, "experience_years")
        if exp_years not in (None, ""):
            meta.append(f"{_('Experience')}: {exp_years} {_('years')}")
        if meta:
            blocks.append(Markup("<p>%s</p>") % escape(" | ".join(meta)))

        skills = [str(s).strip() for s in (result.get("skills") or []) if str(s).strip()]
        if skills:
            blocks.append(
                Markup("<p><strong>%s:</strong> %s</p>")
                % (escape(_("Skills")), escape(", ".join(skills)))
            )

        languages = [
            str(lang).strip()
            for lang in (result.get("languages") or [])
            if str(lang).strip()
        ]
        if languages:
            blocks.append(
                Markup("<p><strong>%s:</strong> %s</p>")
                % (escape(_("Languages")), escape(", ".join(languages)))
            )

        education = result.get("education") or []
        if isinstance(education, list) and education:
            items = []
            for edu in education:
                if not isinstance(edu, dict):
                    continue
                parts = [
                    str(edu.get(k) or "").strip()
                    for k in ("degree", "field", "school", "year")
                    if edu.get(k)
                ]
                if parts:
                    items.append(Markup("<li>%s</li>") % escape(" — ".join(parts)))
            if items:
                blocks.append(
                    Markup("<p><strong>%s</strong></p><ul>%s</ul>")
                    % (escape(_("Education")), Markup("").join(items))
                )

        work_experience = result.get("work_experience") or []
        if isinstance(work_experience, list) and work_experience:
            items = []
            for role in work_experience:
                if not isinstance(role, dict):
                    continue
                header = " — ".join(
                    str(role.get(k) or "").strip()
                    for k in ("role", "company", "period")
                    if role.get(k)
                )
                highlights = str(role.get("highlights") or "").strip()
                if header and highlights:
                    items.append(
                        Markup("<li><strong>%s</strong>: %s</li>")
                        % (escape(header), escape(highlights))
                    )
                elif header:
                    items.append(Markup("<li>%s</li>") % escape(header))
            if items:
                blocks.append(
                    Markup("<p><strong>%s</strong></p><ul>%s</ul>")
                    % (escape(_("Work Experience")), Markup("").join(items))
                )

        return Markup("").join(blocks)

    def _ocr_apply_result(self, result: dict[str, Any], job=None) -> None:
        """Populate applicant contact info, matching tags, and structured CV notes."""
        self.ensure_one()
        vals: dict[str, Any] = {}

        full_name = (self._ocr_selected(result, "name") or "").strip()
        if full_name and not self.partner_name:
            vals["partner_name"] = full_name

        email = (self._ocr_selected(result, "email") or "").strip()
        if email and not self.email_from:
            vals["email_from"] = email

        phone = (
            self._ocr_selected(result, "phone") or self._ocr_selected(result, "mobile") or ""
        ).strip()
        if phone and not self.partner_phone:
            vals["partner_phone"] = phone

        linkedin = (self._ocr_selected(result, "linkedin") or "").strip()
        if linkedin and not self.linkedin_profile:
            vals["linkedin_profile"] = linkedin

        # Link any existing applicant skill tags matching extracted skills
        skills = [str(s).strip() for s in (result.get("skills") or []) if str(s).strip()]
        if skills:
            Category = self.env["hr.applicant.category"]
            matched_tags = Category
            for skill in skills[:15]:
                tag = Category.search([("name", "=ilike", skill)], limit=1)
                if tag:
                    matched_tags |= tag
            if matched_tags:
                vals["categ_ids"] = [Command.link(tag.id) for tag in matched_tags]

        notes_html = self._ocr_build_notes_html(result)
        existing_notes = self.applicant_notes or ""
        if existing_notes:
            vals["applicant_notes"] = Markup("%s<hr/>%s") % (Markup(existing_notes), notes_html)
        else:
            vals["applicant_notes"] = notes_html

        if vals:
            self.write(vals)

        self.message_post(
            body=Markup("<p>%s</p>%s")
            % (escape(_("CV OCR parsing completed.")), notes_html),
            subtype_xmlid="mail.mt_note",
        )
