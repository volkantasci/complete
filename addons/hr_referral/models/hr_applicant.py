# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64
import json

from markupsafe import Markup, escape
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Domain
from odoo.http import request


class HrApplicant(models.Model):
    _inherit = "hr.applicant"

    REFERRAL_FIELDS = frozenset(
        {
            "id",
            "display_name",
            "__last_update",
            "partner_name",
            "job_id",
            "stage_id",
            "active",
            "date_closed",
            "create_date",
            "write_date",
            "kanban_state",
            "sequence",
            "priority",
            "color",
            "application_status",
            "recruiter_id",
            "company_id",
            "department_id",
            "medium_id",
            "source_id",
            "campaign_id",
            "ref_user_id",
            "referral_points_ids",
            "earned_points",
            "referral_state",
            "shared_item_infos",
            "max_points",
            "friend_id",
            "image_head",
            "last_valuable_stage_id",
            "last_stage_id",
            "is_accessible_to_current_user",
        }
    )

    ref_user_id = fields.Many2one(
        "res.users",
        string="Referred By",
        tracking=True,
        copy=False,
        index="btree_not_null",
    )
    referral_points_ids = fields.One2many(
        "hr.referral.points",
        "applicant_id",
        string="Referral Points",
        copy=False,
    )
    earned_points = fields.Integer(
        string="Earned Points", compute="_compute_earned_points"
    )
    referral_state = fields.Selection(
        selection=[
            ("progress", "In Progress"),
            ("hired", "Hired"),
            ("closed", "Not Hired"),
        ],
        string="Referral Status",
        required=True,
        default="progress",
        tracking=True,
        copy=False,
    )
    shared_item_infos = fields.Text(
        string="Referral Stage Progress", compute="_compute_shared_item_infos"
    )
    max_points = fields.Integer(
        string="Maximum Points", related="job_id.max_points", readonly=True
    )
    friend_id = fields.Many2one(
        "hr.referral.friend",
        string="Friend Avatar",
        copy=False,
        index="btree_not_null",
    )
    image_head = fields.Binary(
        string="Friend Avatar Head", related="friend_id.image_head", readonly=True
    )
    last_valuable_stage_id = fields.Many2one(
        "hr.recruitment.stage", string="Last Referral Stage", copy=False
    )
    is_accessible_to_current_user = (
        fields.Boolean(
            string="Accessible to Current User",
            compute="_compute_is_accessible_to_current_user",
            search="_search_is_accessible_to_current_user",
        )
    )

    @api.depends("referral_points_ids.points")
    def _compute_earned_points(
        self,
    ):
        for applicant in self:
            applicant.earned_points = sum(applicant.referral_points_ids.mapped("points"))

    def _referral_stages(self):
        self.ensure_one()
        domain = [("use_in_referral", "=", True)]
        if self.job_id:
            domain = [
                ("use_in_referral", "=", True),
                "|",
                ("job_ids", "=", False),
                ("job_ids", "in", self.job_id.ids),
            ]
        else:
            domain.append(("job_ids", "=", False))
        stages = self.env["hr.recruitment.stage"].sudo().search(
            domain, order="sequence, id"
        )
        if self.company_id:
            stages = stages.filtered(
                lambda stage: not stage.company_id
                or stage.company_id == self.company_id
            )
        return stages

    @api.depends("job_id", "stage_id", "company_id")
    def _compute_shared_item_infos(
        self,
    ):
        for applicant in self:
            stages = applicant._referral_stages()
            current = applicant.stage_id
            items = []
            for stage in stages:
                done = bool(
                    current
                    and (stage.sequence, stage.id) <= (current.sequence, current.id)
                )
                items.append(
                    {
                        "name": stage.name,
                        "points": stage.points,
                        "done": done,
                        "seq": stage.sequence,
                    }
                )
            applicant.shared_item_infos = json.dumps(items)

    @api.depends("interviewer_ids", "job_id.interviewer_ids")
    @api.depends_context("uid")
    def _compute_is_accessible_to_current_user(
        self,
    ):
        user = self.env.user
        is_officer = user.has_group("hr_recruitment.group_hr_recruitment_user")
        for applicant in self:
            if self.env.su or is_officer:
                applicant.is_accessible_to_current_user = True
            else:
                sudo_applicant = applicant.sudo()
                applicant.is_accessible_to_current_user = bool(
                    user in sudo_applicant.interviewer_ids
                    or user in sudo_applicant.job_id.interviewer_ids
                )

    def _search_is_accessible_to_current_user(
        self, operator, value,
    ):
        if operator not in ("=", "!="):
            return NotImplemented
        want = bool(value) if operator == "=" else not bool(value)
        user = self.env.user
        if self.env.su or user.has_group("hr_recruitment.group_hr_recruitment_user"):
            return [("id", "!=", 0)] if want else [("id", "=", 0)]
        if not user.has_group("hr_recruitment.group_hr_recruitment_interviewer"):
            return [("id", "=", 0)] if want else [("id", "!=", 0)]
        domain = Domain.OR(
            [
                Domain("interviewer_ids", "in", [user.id]),
                Domain("job_id.interviewer_ids", "in", [user.id]),
            ]
        )
        if not want:
            domain = ~domain
        return domain

    def _has_field_access(self, field, operation):
        if not super()._has_field_access(field, operation):
            return False
        if self.env.su:
            return True
        if operation == "read" and not self.env.user.has_group(
            "hr_recruitment.group_hr_recruitment_interviewer"
        ):
            return field.name in self.REFERRAL_FIELDS
        return True

    def check_field_access(
        self, field, operation,
    ):
        field_name = getattr(field, "name", field)
        if (
            operation == "read"
            and not self.env.su
            and not self.env.user.has_group(
                "hr_recruitment.group_hr_recruitment_interviewer"
            )
            and field_name not in self.REFERRAL_FIELDS
        ):
            raise AccessError(
                self.env._(
                    "You are not allowed to read the field \"%(field)s\" "
                    "on an applicant.",
                    field=field_name,
                )
            )
        granted = super().check_field_access(field, operation)
        return granted

    def _parse_utm_reference(self, reference):
        if isinstance(reference, models.BaseModel):
            if reference._name == "res.users" and reference:
                return reference.id
            return False
        if not reference or not isinstance(reference, str):
            return False
        model_name, separator, record_id = reference.partition(",")
        if model_name != "res.users" or not separator or not record_id.isdigit():
            return False
        return int(record_id)

    @api.model
    def default_get(self, fields_list):
        result = super().default_get(fields_list)
        reference = result.get("utm_reference") or self.env.context.get(
            "default_utm_reference"
        )
        if not reference:
            try:
                session = request.session
            except Exception:
                session = None
            if session is not None:
                reference = session.get("hr_rec_utm_reference")
            if not reference:
                try:
                    reference = request.cookies.get("odoo_utm_reference")
                except Exception:
                    reference = False
        user_id = self._parse_utm_reference(reference)
        if user_id:
            user = self.env["res.users"].sudo().browse(user_id).exists()
            if user and not user.share:
                if not fields_list or "ref_user_id" in fields_list:
                    result["ref_user_id"] = user.id
                if not fields_list or "source_id" in fields_list:
                    result["source_id"] = (
                        self.env["utm.mixin"]._utm_ref("utm.utm_source_referral").id
                    )
        return result

    def _update_points(
        self, new_state_id, old_state_id,
    ):
        gained_by_applicant = {}
        Stage = self.env["hr.recruitment.stage"]
        Points = self.env["hr.referral.points"].sudo()
        for applicant in self:
            gained = 0
            if not applicant.ref_user_id:
                gained_by_applicant[applicant.id] = 0
                continue
            if not applicant.company_id:
                raise UserError(
                    self.env._(
                        "The applicant must belong to a company before "
                        "referral points can be updated."
                    )
                )
            stages = applicant._referral_stages()
            if isinstance(new_state_id, models.BaseModel):
                new_stage = new_state_id
            else:
                new_stage = Stage.browse(new_state_id) if new_state_id else Stage
            if isinstance(old_state_id, models.BaseModel):
                old_stage = old_state_id
            else:
                old_stage = Stage.browse(old_state_id) if old_state_id else Stage
            if new_stage and not new_stage.exists():
                new_stage = Stage
            if old_stage and not old_stage.exists():
                old_stage = Stage
            if new_stage and (not old_stage or new_stage.sequence > old_stage.sequence):
                if old_stage:
                    old_sequence = old_stage.sequence
                    new_sequence = new_stage.sequence
                    crossed = stages.filtered(
                        lambda stage, os=old_sequence, ns=new_sequence: os
                        < stage.sequence
                        <= ns
                    )
                else:
                    new_sequence = new_stage.sequence
                    crossed = stages.filtered(
                        lambda stage, ns=new_sequence: stage.sequence <= ns
                    )
                for stage in crossed:
                    if not stage.points:
                        continue
                    Points.create(
                        {
                            "applicant_id": applicant.id,
                            "points": stage.points,
                            "ref_user_id": applicant.ref_user_id.id,
                            "stage_id": stage.id,
                            "company_id": applicant.company_id.id,
                        }
                    )
                    gained += stage.points
            elif (
                new_stage
                and old_stage
                and new_stage.sequence < old_stage.sequence
            ):
                new_sequence = new_stage.sequence
                old_sequence = old_stage.sequence
                retreated = stages.filtered(
                    lambda stage, ns=new_sequence, os=old_sequence: ns
                    < stage.sequence
                    <= os
                )
                for stage in retreated:
                    net = sum(
                        Points.search(
                            [
                                ("applicant_id", "=", applicant.id),
                                ("stage_id", "=", stage.id),
                                ("hr_referral_reward_id", "=", False),
                            ]
                        ).mapped("points")
                    )
                    if net > 0:
                        Points.create(
                            {
                                "applicant_id": applicant.id,
                                "points": -net,
                                "ref_user_id": applicant.ref_user_id.id,
                                "stage_id": stage.id,
                                "company_id": applicant.company_id.id,
                            }
                        )
            if new_stage:
                new_sequence = new_stage.sequence
                eligible = stages.filtered(
                    lambda stage, ns=new_sequence: stage.sequence <= ns
                )
                if eligible:
                    applicant.sudo().write(
                        {"last_valuable_stage_id": eligible[-1].id}
                    )
            gained_by_applicant[applicant.id] = gained
        return gained_by_applicant

    def _send_notification(self, gained_points=0, event="progress", new_stage=False):
        for applicant in self:
            if not applicant.ref_user_id:
                continue
            referrer = applicant.ref_user_id.sudo()
            if not referrer.partner_id:
                continue
            company = applicant.company_id or self.env.company
            balance = sum(
                self.env["hr.referral.points"]
                .sudo()
                .search(
                    [
                        ("ref_user_id", "=", referrer.id),
                        ("company_id", "=", company.id),
                    ]
                )
                .mapped("points")
            )
            candidate = applicant.partner_name or self.env._("A candidate")
            job_name = applicant.job_id.name or ""
            if event == "hired":
                subject = self.env._("Your referral was hired")
                status_text = self.env._("has been hired")
            elif event == "refused":
                subject = self.env._("Your referral was not selected")
                status_text = self.env._("was not selected")
            else:
                subject = self.env._("Your referral is moving forward")
                status_text = self.env._("is moving forward")
            stage_name = new_stage.name if new_stage else (
                applicant.stage_id.name or ""
            )
            rewards_url = "/odoo/action-hr_referral.action_hr_referral_rewards_shop"
            body = Markup(
                "<p>%(candidate)s %(status)s for %(job)s.</p>"
                "<p>Stage: %(stage)s</p>"
                "<p>Points earned: %(gained)s<br/>New balance: %(balance)s</p>"
                "<p><a href=\"%(url)s\">%(rewards)s</a></p>"
            ) % {
                "candidate": str(escape(candidate)),
                "status": str(escape(status_text)),
                "job": str(escape(job_name)),
                "stage": str(escape(stage_name)),
                "gained": gained_points,
                "balance": balance,
                "url": rewards_url,
                "rewards": str(escape(self.env._("Rewards"))),
            }
            author = self.env.user.partner_id
            applicant.sudo().message_notify(
                partner_ids=referrer.partner_id.ids,
                subject=subject,
                body=body,
                author_id=author.id if author else False,
                email_from=self.env.user.email_formatted
                or self.env.user.email
                or False,
                model_description=self.env._("Applicant"),
            )

    @api.model_create_multi
    def create(self, vals_list):
        source_referral = self.env["utm.mixin"]._utm_ref("utm.utm_source_referral")
        prepared = []
        for vals in vals_list:
            values = dict(vals)
            if not values.get("ref_user_id") and values.get("utm_reference"):
                user_id = self._parse_utm_reference(values.get("utm_reference"))
                if user_id:
                    values["ref_user_id"] = user_id
            if values.get("ref_user_id") and not values.get("source_id"):
                values["source_id"] = source_referral.id
            prepared.append(values)
        applicants = super().create(prepared)
        for applicant in applicants:
            if not applicant.ref_user_id:
                continue
            applicant._update_points(applicant.stage_id.id or False, False)
            state = "hired" if applicant.stage_id.hired_stage else "progress"
            if state != applicant.referral_state:
                applicant.sudo().write({"referral_state": state})
        return applicants

    def write(self, vals):
        old_stages = {applicant.id: applicant.stage_id for applicant in self}
        old_refs = {applicant.id: applicant.ref_user_id for applicant in self}
        result = super().write(vals)
        if "ref_user_id" in vals:
            for applicant in self:
                if old_refs.get(applicant.id) == applicant.ref_user_id:
                    continue
                previous_points = (
                    self.env["hr.referral.points"]
                    .sudo()
                    .search([("applicant_id", "=", applicant.id)])
                )
                previous_points.unlink()
                applicant.sudo().write({"last_valuable_stage_id": False})
                if applicant.ref_user_id:
                    applicant._update_points(applicant.stage_id.id or False, False)
                    if applicant.stage_id.hired_stage:
                        state = "hired"
                    elif applicant.referral_state != "closed":
                        state = "progress"
                    else:
                        state = applicant.referral_state
                    if state != applicant.referral_state:
                        applicant.sudo().write({"referral_state": state})
        elif "stage_id" in vals:
            for applicant in self:
                if not applicant.ref_user_id:
                    continue
                old_stage = old_stages.get(applicant.id) or self.env["hr.recruitment.stage"]
                gained_map = applicant._update_points(
                    applicant.stage_id.id or False,
                    old_stage.id or False,
                )
                gained = gained_map.get(applicant.id, 0)
                new_stage = applicant.stage_id
                state = applicant.referral_state
                if new_stage and new_stage.hired_stage:
                    state = "hired"
                elif (
                    old_stage
                    and old_stage.hired_stage
                    and not (new_stage and new_stage.hired_stage)
                    and state != "closed"
                ):
                    state = "progress"
                elif (
                    state == "hired"
                    and old_stage
                    and new_stage
                    and new_stage.sequence < old_stage.sequence
                ):
                    state = "progress"
                if state != applicant.referral_state:
                    applicant.sudo().write({"referral_state": state})
                if new_stage and (
                    not old_stage or new_stage.sequence > old_stage.sequence
                ):
                    applicant._send_notification(
                        gained_points=gained,
                        event="hired" if state == "hired" else "progress",
                        new_stage=new_stage,
                    )
        return result

    def reset_applicant(self):
        result = super().reset_applicant()
        for applicant in self:
            if applicant.ref_user_id and applicant.referral_state != "progress":
                applicant.sudo().write({"referral_state": "progress"})
        return result

    def choose_a_friend(
        self, friend_id,
    ):
        self.ensure_one()
        is_officer = self.env.user.has_group(
            "hr_recruitment.group_hr_recruitment_user"
        )
        if not is_officer and self.ref_user_id != self.env.user:
            raise AccessError(
                self.env._("You cannot change the avatar of this referral.")
            )
        friend = (
            friend_id
            if isinstance(friend_id, models.BaseModel)
            else self.env["hr.referral.friend"].browse(friend_id)
        )
        friend.ensure_one()
        if not friend.exists():
            raise UserError(self.env._("The selected avatar does not exist."))
        self.sudo().write({"friend_id": friend.id})
        return True

    def _serialize_image(self, value):
        if not value:
            return False
        if hasattr(value, "to_base64"):
            return value.to_base64()
        if isinstance(value, bytes):
            return base64.b64encode(value).decode()
        return value

    def _serialize_referral_applicant(self, applicant):
        stages = []
        if applicant.shared_item_infos:
            try:
                stages = json.loads(applicant.shared_item_infos)
            except (TypeError, ValueError):
                stages = []
        return {
            "id": applicant.id,
            "name": applicant.partner_name or "",
            "job_id": applicant.job_id.id or False,
            "job_name": applicant.job_id.name or "",
            "stage_id": applicant.stage_id.id or False,
            "stage_name": applicant.stage_id.name or "",
            "referral_state": applicant.referral_state,
            "earned_points": applicant.earned_points,
            "max_points": applicant.max_points,
            "friend_id": applicant.friend_id.id or False,
            "friend_name": applicant.friend_id.name or "",
            "friend_image": self._serialize_image(applicant.friend_id.image),
            "image_head": self._serialize_image(applicant.friend_id.image_head),
            "position": applicant.friend_id.position or "back",
            "stages": stages,
            "recruiter_name": applicant.recruiter_id.name or "",
            "date_closed": applicant.date_closed
            and fields.Datetime.to_string(applicant.date_closed),
        }

    @api.model
    def _serialize_referral_onboarding(self):
        user_sudo = self.env.user.sudo()
        slides = self.env["hr.referral.onboarding"].sudo().search(
            [("company_id", "in", [self.env.company.id, False])]
        )
        return {
            "completed": bool(user_sudo.hr_referral_onboarding_page),
            "slides": [
                {
                    "id": slide.id,
                    "text": slide.text or "",
                    "image": self._serialize_image(slide.image),
                    "sequence": slide.sequence,
                }
                for slide in slides
            ],
        }

    @api.model
    def _serialize_level(self, level):
        if not level:
            return False
        return {
            "id": level.id,
            "name": level.name or "",
            "points": level.points,
            "image": self._serialize_image(level.image),
        }

    @api.model
    def retrieve_referral_welcome_screen(self, friend_limit=8):
        user = self.env.user
        friends = self.env["hr.referral.friend"].sudo().search([], order="id")
        limit = friend_limit if isinstance(friend_limit, int) and friend_limit > 0 else 8
        hired_applicants = (
            self.env["hr.applicant"]
            .sudo()
            .search(
                [
                    ("ref_user_id", "=", user.id),
                    ("referral_state", "=", "hired"),
                ],
                order="id",
            )
        )
        pending = hired_applicants.filtered(lambda app: not app.friend_id)
        user_sudo = user.sudo()
        return {
            "onboarding": self._serialize_referral_onboarding(),
            "friends": [
                {
                    "id": friend.id,
                    "name": friend.name or "",
                    "position": friend.position,
                    "image": self._serialize_image(friend.image),
                    "image_head": self._serialize_image(friend.image_head),
                }
                for friend in friends[:limit]
            ],
            "pending_avatar_applicants": [
                {
                    "id": app.id,
                    "name": app.partner_name or "",
                    "job_name": app.job_id.name or "",
                }
                for app in pending
            ],
            "user": {
                "id": user.id,
                "name": user.name or "",
                "onboarding_completed": bool(user_sudo.hr_referral_onboarding_page),
            },
        }

    @api.model
    def retrieve_referral_data(
        self,
    ):
        user = self.env.user
        user_sudo = user.sudo()
        company = self.env.company
        Points = self.env["hr.referral.points"].sudo()
        all_points = Points.search([("ref_user_id", "=", user.id)])
        company_ids = set(self.env.companies.ids) | {company.id}
        scoped_points = all_points.filtered(
            lambda point: point.company_id.id in company_ids
        )
        lifetime_points = scoped_points.filtered(
            lambda point: not point.hr_referral_reward_id
        )
        total_points = sum(lifetime_points.mapped("points"))
        to_spend = sum(scoped_points.mapped("points"))
        Level = self.env["hr.referral.level"].sudo()
        levels = Level.search([], order="points, id")
        current_level = user_sudo.hr_referral_level_id or levels[:1]
        next_level = levels.filtered(
            lambda level: current_level
            and (level.points, level.id) > (current_level.points, current_level.id)
        )[:1]
        if not current_level:
            progress = 0
        elif not next_level:
            progress = 100
        else:
            gap = next_level.points - current_level.points
            capped_earned = min(total_points, next_level.points)
            progress = (
                round(100.0 * (capped_earned - current_level.points) / gap)
                if gap
                else 100
            )
            progress = max(0, min(100, progress))
        can_level_up = bool(next_level and total_points >= next_level.points)
        today = fields.Date.context_today(self)
        alerts = self.env["hr.referral.alert"].sudo().search(
            [
                ("active", "=", True),
                ("company_id", "in", [company.id, False]),
                "|",
                ("date_from", "=", False),
                ("date_from", "<=", today),
                "|",
                ("date_to", "=", False),
                ("date_to", ">=", today),
            ]
        )
        alerts = alerts.filtered(lambda alert: user.id not in alert.dismissed_user_ids.ids)
        friends = self.env["hr.referral.friend"].sudo().search([], order="id")
        applicants = (
            self.env["hr.applicant"]
            .sudo()
            .search([("ref_user_id", "=", user.id)], order="id desc")
        )
        serialized_applicants = [
            self._serialize_referral_applicant(applicant) for applicant in applicants
        ]
        hired = applicants.filtered(lambda app: app.referral_state == "hired")
        paid_friends = hired.filtered(lambda app: app.friend_id)
        pending_avatar = hired.filtered(lambda app: not app.friend_id)
        background_data = self.env["res.company"].get_referral_background_data()
        user_image = user_sudo.partner_id.image_128 if user_sudo.partner_id else False
        return {
            "user": {
                "id": user.id,
                "name": user.name or "",
                "image": self._serialize_image(user_image),
                "onboarding_completed": bool(user_sudo.hr_referral_onboarding_page),
            },
            "points": {
                "total": total_points,
                "to_spend": to_spend,
                "earned": total_points,
            },
            "total_points": total_points,
            "to_spend": to_spend,
            "level": self._serialize_level(current_level),
            "next_level": self._serialize_level(next_level),
            "progress": progress,
            "can_level_up": can_level_up,
            "alerts": [
                {
                    "id": alert.id,
                    "name": alert.name or "",
                    "onclick": alert.onclick,
                    "url": alert.url or "",
                }
                for alert in alerts
            ],
            "friends": [
                {
                    "id": friend.id,
                    "name": friend.name or "",
                    "position": friend.position,
                    "image": self._serialize_image(friend.image),
                    "image_head": self._serialize_image(friend.image_head),
                }
                for friend in friends
            ],
            "hired_friends": [
                {
                    "id": applicant.id,
                    "name": applicant.partner_name or "",
                    "job_name": applicant.job_id.name or "",
                    "friend_id": applicant.friend_id.id,
                    "friend_name": applicant.friend_id.name or "",
                    "image": self._serialize_image(applicant.friend_id.image),
                    "image_head": self._serialize_image(applicant.friend_id.image_head),
                    "position": applicant.friend_id.position or "back",
                }
                for applicant in paid_friends
            ],
            "applicants": serialized_applicants,
            "stats": {
                "total": len(applicants),
                "ongoing": len(
                    applicants.filtered(lambda app: app.referral_state == "progress")
                ),
                "successful": len(hired),
            },
            "pending_avatar_applicants": [
                {
                    "id": app.id,
                    "name": app.partner_name or "",
                    "job_name": app.job_id.name or "",
                }
                for app in pending_avatar
            ],
            "onboarding": self._serialize_referral_onboarding(),
            "background": background_data.get("background") or False,
            "show_grass": background_data.get("show_grass", True),
            "company_id": company.id,
        }

    @api.model
    def upgrade_level(self):
        return self.env.user.sudo().upgrade_level()

    def set_referral_state(self, state):
        self.ensure_one()
        if state in dict(self._fields["referral_state"].selection):
            self.sudo().write({"referral_state": state})
        return True
