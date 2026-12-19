# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64
from pathlib import Path

from odoo import api, fields, models

_DEFAULT_BACKGROUND_PATH = Path(__file__).resolve().parent.parent / "static/img/background.svg"


class ResCompany(models.Model):
    _inherit = "res.company"

    def _default_referral_background(self):
        data = _DEFAULT_BACKGROUND_PATH.read_bytes()
        encoded = base64.b64encode(data)
        return encoded.decode("utf-8")

    @api.model
    def _default_referral_background_bytes(self):
        return _DEFAULT_BACKGROUND_PATH.read_bytes()

    hr_referral_background = fields.Image(
        string="Referral Dashboard Background",
        required=True,
        default=lambda self: self._default_referral_background(),
        max_width=1920,
        max_height=1080,
    )

    def _is_default_referral_background(self, value):
        if not value:
            return True
        if hasattr(value, "content"):
            value = value.content
        if isinstance(value, bytes):
            if value.startswith(b"<"):
                raw = value
            else:
                try:
                    raw = base64.b64decode(value)
                except Exception:
                    raw = value
        else:
            text = str(value)
            if text.lstrip().startswith("<"):
                raw = text.encode()
            else:
                try:
                    raw = base64.b64decode(text)
                except Exception:
                    raw = text.encode()
        return raw == self._default_referral_background_bytes()

    def write(self, vals):
        result = super().write(vals)
        if "hr_referral_background" in vals:
            is_default = self._is_default_referral_background(
                vals.get("hr_referral_background")
            )
            self.env["ir.config_parameter"].sudo().set_bool(
                "hr_referral.show_grass", is_default
            )
        return result

    @api.model
    def _init_default_background(
        self,
    ):
        default = self._default_referral_background()
        companies = self.search([])
        for company in companies:
            if not company.hr_referral_background:
                company.write({"hr_referral_background": default})
        params = self.env["ir.config_parameter"].sudo()
        if params.get_bool("hr_referral.show_grass", None) is None:
            params.set_bool("hr_referral.show_grass", True)
        return True

    @api.model
    def get_referral_background_data(self):
        company = self.env.company
        background = company.hr_referral_background
        if hasattr(background, "to_base64"):
            background = background.to_base64()
        elif isinstance(background, bytes):
            background = base64.b64encode(background).decode()
        return {
            "company_id": company.id,
            "background": background or False,
            "show_grass": self.env["ir.config_parameter"]
            .sudo()
            .get_bool("hr_referral.show_grass", True),
        }
