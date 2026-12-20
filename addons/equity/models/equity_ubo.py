# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import base64

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class EquityUbo(models.Model,):
    _name = "equity.ubo"
    _description = (
        "Ultimate Beneficial Owner"
    )
    _inherit = ["mail.thread"]
    _order = "partner_id, id"

    _unique_partner_holder = models.Constraint(
        "unique(partner_id, holder_id)",
        "A beneficial owner can only be registered once per company.",
    )

    company_id = fields.Many2one(
        "res.company",
        string="Company",
        related="partner_id.company_id",
        store=True,
        readonly=True,
    )
    partner_id = fields.Many2one(
        "res.partner",
        string="Company",
        domain="[('is_company', '=', True)]",
        required=True,
        index=True,
        tracking=True,
    )
    holder_id = fields.Many2one(
        "res.partner",
        string="Beneficial Owner",
        domain=(
            "['&', ('is_company', '=', False), '|', "
            "('company_id', '=', False), ('company_id', '=', company_id)]"
        ),
        required=True,
        index=True,
        tracking=True,
    )
    start_date = fields.Date(
        string="Control Start Date",
        default=fields.Date.context_today,
        required=True,
    )
    end_date = fields.Date(string="Control End Date",)
    control_method = fields.Selection(selection=[
            ("co_1", "Company - Category 1: Capital ownership or voting rights"),
            ("co_2", "Company - Category 2: Indirect ownership or control"),
            ("co_3", "Company - Category 3: Executive officer or management"),
            ("ngo_1", "NGO - Category 1: Capital ownership or voting rights"),
            ("ngo_2", "NGO - Category 2: Executive officer or management"),
            ("ngo_3", "NGO - Category 3: Partnership or association"),
            ("ngo_4", "NGO - Category 4: Other influence or control"),
            ("ngo_5", "NGO - Category 5: Legal representative"),
            ("ngo_6", "NGO - Category 6: Founder or beneficiary"),
        ],
        string="Control Method",
        default="co_1",
        required=True,
        tracking=True,
    )
    has_percentages = fields.Boolean(
        string="Has Ownership Percentages",
        compute="_compute_control_method_flags",
    )
    ownership = fields.Float(string="Ownership %", tracking=True)
    voting_rights = fields.Float(string="Voting Rights %", tracking=True)
    has_auth_rep_role = fields.Boolean(
        string="Has Authorized Representative Role",
        compute="_compute_control_method_flags",
    )
    auth_rep_role = fields.Selection(
        selection=[
            ("board_member", "Board Member"),
            ("managing_director", "Managing Director"),
            ("chairman", "Chairman"),
            ("auditor", "Auditor"),
            ("liquidator", "Liquidator"),
            ("ceo", "Chief Executive Officer"),
            ("secretary", "Secretary"),
            ("treasurer", "Treasurer"),
        ],
        string="Authorized Representative Role",
    )
    attachment_expiration_date = fields.Date(string="Attachment Expiration Date")
    attachment_ids = fields.One2many(
        "ir.attachment",
        "res_id",
        string="Identity Documents",
        domain=[("res_model", "=", "equity.ubo")],
    )

    @api.depends("control_method")
    def _compute_control_method_flags(self):
        for ubo in self:
            ubo.has_percentages = ubo.control_method in ("co_1",)
            ubo.has_auth_rep_role = ubo.control_method in ("co_3", "ngo_2")

    @api.constrains("partner_id", "holder_id")
    def _check_holder_company(self) -> None:
        for ubo in self:
            if not ubo.partner_id or not ubo.holder_id:
                continue
            if ubo.holder_id.is_company:
                raise ValidationError(
                    _("A beneficial owner must be an individual contact, not a company.")
                )
            company = ubo.partner_id.company_id
            holder_company = ubo.holder_id.company_id
            if not company or not holder_company or holder_company == company:
                continue
            if holder_company.parent_path.startswith(company.parent_path):
                continue
            if company.parent_path.startswith(holder_company.parent_path):
                continue
            raise ValidationError(
                _(
                    "%(holder)s belongs to a company outside the scope of %(company)s.",
                    holder=ubo.holder_id.display_name,
                    company=ubo.partner_id.display_name,
                )
            )

    @api.onchange("control_method")
    def _onchange_control_method(self) -> None:
        if not self.has_percentages:
            self.ownership = 0.0
            self.voting_rights = 0.0
        if not self.has_auth_rep_role:
            self.auth_rep_role = False

    def _get_control_method_label(self):
        self.ensure_one()
        return dict(self._fields["control_method"].selection).get(
            self.control_method, self.control_method or ""
        )

    def _get_auth_rep_role_label(self):
        self.ensure_one()
        return dict(self._fields["auth_rep_role"].selection).get(
            self.auth_rep_role, self.auth_rep_role or ""
        )

    def action_open_ubo_form(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Beneficial Owner"),
            "res_model": "equity.ubo",
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def _as_date(self, value):
        if not value:
            return False
        try:
            return fields.Date.to_date(value) or False
        except (TypeError, ValueError):
            return False

    def _as_boolean(self, value):
        if isinstance(value, str):
            return value.strip().lower() in ("1", "true", "yes", "on")
        return bool(value)

    def _decode_attachment_payload(self, datas):
        if isinstance(datas, bytes):
            return datas
        if not isinstance(datas, str):
            return b""
        value = datas.strip()
        if value.startswith("data:") and "," in value:
            value = value.split(",", 1)[1]
        try:
            return base64.b64decode(value)
        except Exception:
            return value.encode()

    def _create_signed_ubo_report(self, company, rep_name, rep_position):
        report_data = {
            "representative_name": rep_name or company.name,
            "representative_position": rep_position or "",
        }
        Report = self.env["ir.actions.report"].sudo()
        content = b""
        try:
            rendered, rendered_type = Report.with_context(
                force_report_rendering=bool(
                    self.env.context.get("equity_force_ubo_pdf")
                )
            )._render_qweb_pdf(
                "equity.action_equity_ubo_report",
                [company.id],
                data=report_data,
            )
            if rendered and rendered_type == "pdf":
                content = rendered
            elif rendered:
                content = rendered
        except Exception:
            try:
                rendered, _rendered_type = Report._render_qweb_html(
                    "equity.action_equity_ubo_report",
                    [company.id],
                    data=report_data,
                )
                content = rendered or b""
            except Exception:
                content = b""
        return self.env["ir.attachment"].sudo().create(
            {
                "name": company._get_ubo_report_filename(),
                "type": "binary",
                "raw": content,
                "mimetype": "application/pdf",
                "res_model": "res.partner",
                "res_id": company.id,
            }
        )

    @api.model
    def submit_ubo_form_data(self, partner_id, data) -> dict:
        company = self.env["res.partner"].sudo().browse(partner_id).exists()
        if not company:
            raise ValidationError(_("The company for this UBO form could not be found."))
        payload = data or {}
        if isinstance(payload, list):
            holders_data = payload
            rep_name = ""
            rep_position = ""
        else:
            holders_data = (
                payload.get("holders")
                or payload.get("ubos")
                or payload.get("owners")
                or []
            )
            rep_name = (
                payload.get("representative_name")
                or payload.get("rep_name")
                or ""
            )
            rep_position = (
                payload.get("representative_position")
                or payload.get("rep_position")
                or ""
            )
            if not holders_data and (payload.get("name") or payload.get("holder_id")):
                holders_data = [payload]

        Ubo = self.env["equity.ubo"].sudo()
        Partner = self.env["res.partner"].sudo()
        ubo_ids = []
        for holder_data in holders_data:
            if not isinstance(holder_data, dict):
                continue
            ubo_id = holder_data.get("id") or holder_data.get("ubo_id")
            if isinstance(ubo_id, dict):
                ubo_id = ubo_id.get("id")
            holder_value = holder_data.get("holder_id") or holder_data.get("holderId")
            if isinstance(holder_value, dict):
                holder_value = holder_value.get("id")
            name = holder_data.get("name") or holder_data.get("holder_name")
            email = holder_data.get("email")
            phone = holder_data.get("phone")

            ubo = Ubo.browse()
            holder = Partner.browse()
            if ubo_id:
                ubo = Ubo.browse(int(ubo_id)).exists()
                if not ubo or ubo.partner_id != company:
                    raise ValidationError(
                        _("This beneficial owner record does not belong to the company.")
                    )
                holder = ubo.holder_id
            if not holder and holder_value:
                holder = Partner.browse(int(holder_value)).exists()
                if not holder:
                    raise ValidationError(_("The selected holder contact could not be found."))
            if not holder:
                if email:
                    holder = Partner.search(
                        [("email", "=", email), ("is_company", "=", False)],
                        limit=1,
                    )
                if not holder:
                    holder = Partner.create(
                        {
                            "name": name or _("Beneficial Owner"),
                            "is_company": False,
                            "email": email or False,
                            "phone": phone or False,
                        }
                    )
            duplicate = Ubo.search(
                [("partner_id", "=", company.id), ("holder_id", "=", holder.id)]
            )
            if ubo_id:
                duplicate = duplicate.filtered(
                    lambda record, current_ubo=ubo: record.id != current_ubo.id
                )
            if duplicate:
                raise ValidationError(
                    _(
                        "%(holder)s is already listed as a beneficial owner of this company.",
                        holder=holder.display_name,
                    )
                )

            partner_updates = {}
            if name:
                partner_updates["name"] = name
            if "email" in holder_data and holder_data.get("email") is not None:
                partner_updates["email"] = holder_data.get("email") or False
            if "phone" in holder_data and holder_data.get("phone") is not None:
                partner_updates["phone"] = holder_data.get("phone") or False
            birth_date = holder_data.get("birth_date") or holder_data.get("birthDate")
            if birth_date is not None:
                partner_updates["birth_date"] = self._as_date(birth_date)
            birth_place = holder_data.get("birth_place")
            if birth_place is None:
                birth_place = holder_data.get("birthPlace")
            if birth_place is not None:
                partner_updates["ubo_birth_place"] = birth_place or False
            national_identifier = holder_data.get("national_identifier")
            if national_identifier is None:
                national_identifier = holder_data.get("nationalIdentifier")
            if national_identifier is not None:
                partner_updates["ubo_national_identifier"] = national_identifier or False
            if "pep" in holder_data or "ubo_pep" in holder_data or "isPep" in holder_data:
                pep_value = holder_data.get(
                    "pep", holder_data.get("ubo_pep", holder_data.get("isPep"))
                )
                partner_updates["ubo_pep"] = self._as_boolean(pep_value)
            if partner_updates:
                holder.write(partner_updates)

            start_date = self._as_date(
                holder_data.get("start_date")
                or holder_data.get("startDate")
                or fields.Date.context_today(Ubo)
            )
            end_date = self._as_date(
                holder_data.get("end_date") or holder_data.get("endDate")
            )
            control_method = (
                holder_data.get("control_method")
                or holder_data.get("controlMethod")
                or "co_1"
            )
            try:
                ownership = float(holder_data.get("ownership") or 0.0)
            except (TypeError, ValueError):
                ownership = 0.0
            try:
                voting_rights = float(
                    holder_data.get("voting_rights")
                    or holder_data.get("votingRights")
                    or 0.0
                )
            except (TypeError, ValueError):
                voting_rights = 0.0
            ubo_values = {
                "partner_id": company.id,
                "holder_id": holder.id,
                "start_date": start_date,
                "end_date": end_date,
                "control_method": control_method,
                "ownership": ownership if control_method == "co_1" else 0.0,
                "voting_rights": voting_rights if control_method == "co_1" else 0.0,
                "auth_rep_role": (
                    holder_data.get("auth_rep_role")
                    or holder_data.get("authRepRole")
                    or False
                )
                if control_method in ("co_3", "ngo_2")
                else False,
                "attachment_expiration_date": self._as_date(
                    holder_data.get("attachment_expiration_date")
                    or holder_data.get("expirationDate")
                ),
            }
            if ubo_id:
                ubo.write(ubo_values)
            else:
                ubo = Ubo.create(ubo_values)

            attachments = (
                holder_data.get("attachments")
                or holder_data.get("documents")
                or []
            )
            for attachment in attachments:
                if not isinstance(attachment, dict):
                    continue
                datas = (
                    attachment.get("datas")
                    or attachment.get("data")
                    or attachment.get("content")
                )
                if not datas:
                    continue
                raw = self._decode_attachment_payload(datas)
                self.env["ir.attachment"].sudo().create(
                    {
                        "name": attachment.get("name") or _("Identity Document"),
                        "type": "binary",
                        "raw": raw,
                        "mimetype": attachment.get("mimetype")
                        or attachment.get("type")
                        or "application/octet-stream",
                        "res_model": "equity.ubo",
                        "res_id": ubo.id,
                    }
                )
            ubo_ids.append(ubo.id)

        report_attachment = self._create_signed_ubo_report(company, rep_name, rep_position)
        activity_type = self.env.ref("equity.equity_ubo_form_mail_activity")
        activities = self.env["mail.activity"].sudo().search(
            [
                ("res_model", "=", self.env["res.partner"]._name),
                ("res_id", "=", company.id),
                ("activity_type_id", "=", activity_type.id),
            ]
        )
        if activities:
            activities.action_feedback(
                feedback=_("UBO form submitted through the portal for %s.", company.display_name)
            )
        return {
            "ubo_ids": ubo_ids,
            "attachment_id": report_attachment.id,
            "representative_name": rep_name,
            "representative_position": rep_position,
        }
