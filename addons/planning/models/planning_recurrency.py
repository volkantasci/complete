# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from dateutil.relativedelta import relativedelta
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


def _shift_step_delta(interval: int, unit: str) -> relativedelta:
    mapping = {
        "day": {"days": interval},
        "week": {"weeks": interval},
        "month": {"months": interval},
        "year": {"years": interval},
    }
    return relativedelta(**mapping.get(unit, {"weeks": interval}))


class PlanningRecurrency(models.Model):
    _name = "planning.recurrency"
    _description = "Planning Recurrence"

    _check_repeat_interval = models.Constraint(
        "CHECK(repeat_interval >= 1)",
        "Recurrence interval must be at least 1.",
    )
    _check_repeat_until_required = models.Constraint(
        "CHECK(repeat_type != 'until' OR repeat_until IS NOT NULL)",
        "A repeat-until date is required when recurrence stops on a date.",
    )
    _check_repeat_number_non_negative = models.Constraint(
        "CHECK(repeat_type != 'x_times' OR repeat_number >= 0)",
        "Number of repetitions cannot be negative.",
    )

    slot_ids = fields.One2many("planning.slot", "recurrency_id", string="Related Shifts")
    repeat_interval = fields.Integer(string="Repeat Every", default=1, required=True)
    repeat_unit = fields.Selection(
        [
            ("day", "Days"),
            ("week", "Weeks"),
            ("month", "Months"),
            ("year", "Years"),
        ],
        string="Repeat Unit",
        default="week",
        required=True,
    )
    repeat_type = fields.Selection(
        [
            ("forever", "Forever"),
            ("until", "Until"),
            ("x_times", "Number of Occurrences"),
        ],
        string="Repeat Type",
        default="forever",
        required=True,
    )
    repeat_until = fields.Datetime(string="Repeat Until")
    repeat_number = fields.Integer(string="Repetitions", default=1)
    last_generated_end_datetime = fields.Datetime(string="Last Generated End", readonly=True)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        readonly=True,
        default=lambda self: self.env.company,
    )

    @api.constrains("repeat_type", "repeat_number", "repeat_until", "repeat_interval")
    def _check_recurrency_bounds(self):
        for rec in self:
            if rec.repeat_interval < 1:
                raise ValidationError(_("Recurrence interval must be at least 1."))
            if rec.repeat_type == "until" and not rec.repeat_until:
                raise ValidationError(_("Provide an end date for this recurring schedule."))
            if rec.repeat_type == "x_times" and rec.repeat_number < 0:
                raise ValidationError(_("Occurrence count cannot be negative."))

    @api.constrains("company_id", "slot_ids")
    def _check_same_company(self):
        for rec in self:
            comp = rec.company_id
            bad = rec.slot_ids.filtered(lambda s, c=comp: s.company_id != c)
            if bad:
                raise ValidationError(
                    _("All recurring shifts must belong to the same company as their recurrence.")
                )

    def _get_generation_horizon(self, base_slot):
        """Return UTC naive upper bound for generating occurrences of ``self``."""
        self.ensure_one()
        months_ahead = max(1, self.company_id.planning_generation_interval or 6)
        horizon = datetime.utcnow() + relativedelta(months=months_ahead)
        if self.repeat_type == "until" and self.repeat_until:
            horizon = min(horizon, self.repeat_until)

        # Bound by employee active contract/departure end if applicable
        if base_slot and base_slot.employee_ids:
            contract_ends = []
            for emp in base_slot.employee_ids.sudo():
                dep_date = getattr(emp, "departure_date", False)
                if dep_date:
                    dep_dt = datetime.combine(dep_date, datetime.max.time()).replace(microsecond=0)
                    if base_slot.start_datetime and base_slot.start_datetime <= dep_dt:
                        contract_ends.append(dep_dt)
            if contract_ends:
                horizon = min(horizon, min(contract_ends))
        return horizon

    def _repeat_slot(self, stop_datetime=None):
        """Generate missing Draft occurrences for each recurrence in ``self``."""
        Slot = self.env["planning.slot"]
        created_all = Slot
        for rec in self:
            ordered = rec.slot_ids.filtered(lambda s: s.start_datetime and s.end_datetime).sorted(
                key=lambda s: (s.start_datetime, s.id)
            )
            if not ordered:
                continue
            anchor = ordered[-1]
            tz_name = (
                self.env.user.tz
                or rec.company_id.tz
                or "UTC"
            )
            tz = ZoneInfo(tz_name)
            utc = ZoneInfo("UTC")

            horizon = stop_datetime or rec._get_generation_horizon(ordered[0])
            delta = _shift_step_delta(rec.repeat_interval, rec.repeat_unit)

            # Determine whether anchor itself starts on a company non-working day
            comp_cal = rec.company_id.resource_calendar_id
            anchor_start_utc = anchor.start_datetime.replace(tzinfo=utc)
            anchor_end_utc = anchor.end_datetime.replace(tzinfo=utc)
            anchor_local_start = anchor_start_utc.astimezone(tz)
            duration_delta = anchor_end_utc - anchor_start_utc

            anchor_on_company_offday = False
            if comp_cal:
                comp_ivs = comp_cal._work_intervals_batch(anchor_start_utc, anchor_end_utc)[False]
                anchor_on_company_offday = not bool(comp_ivs)

            existing_count = len(ordered)
            max_occurrences = (
                rec.repeat_number if rec.repeat_type == "x_times" else None
            )

            cursor_local_start = anchor_local_start
            last_end_utc = anchor.end_datetime
            vals_to_create = []
            safety = 0

            while safety < 500:
                safety += 1
                planned_so_far = existing_count + len(vals_to_create)
                if max_occurrences is not None and planned_so_far >= max_occurrences:
                    break
                next_local_start = cursor_local_start + delta
                cursor_local_start = next_local_start
                # Keep wall-clock time across DST changes
                next_start_utc_aware = next_local_start.astimezone(utc)
                next_end_utc_aware = next_start_utc_aware + duration_delta
                next_start_naive = next_start_utc_aware.replace(tzinfo=None)
                next_end_naive = next_end_utc_aware.replace(tzinfo=None)

                if next_start_naive > horizon:
                    break

                # Skip company non-working days unless flexible resource or anchor was off-day
                has_flexible = any(
                    r._is_flexible() or r._is_fully_flexible() for r in anchor.resource_ids
                )
                if comp_cal and not has_flexible and not anchor_on_company_offday:
                    day_local = next_local_start.replace(
                        hour=0, minute=0, second=0, microsecond=0
                    )
                    day_start = day_local.astimezone(utc)
                    day_end = day_start + timedelta(days=1)
                    if not comp_cal._work_intervals_batch(day_start, day_end)[False]:
                        last_end_utc = next_end_naive
                        continue

                # Check resource availability (working + no >100% conflict)
                assigned_resources = anchor.resource_ids
                if assigned_resources:
                    avail_ids = Slot._filter_available_resource_ids(
                        assigned_resources,
                        next_start_naive,
                        next_end_naive,
                        anchor.allocated_percentage or 100.0,
                    )
                    if len(avail_ids) == len(assigned_resources):
                        target_res_cmds = [(6, 0, avail_ids)]
                    else:
                        # Turn busy/unavailable occurrences into Open Shifts (human)
                        human_only = anchor.resource_ids.filtered(
                            lambda r: r.resource_type == "user"
                        )
                        if human_only:
                            target_res_cmds = [(6, 0, [])]
                        else:
                            target_res_cmds = [(6, 0, avail_ids)]
                else:
                    target_res_cmds = [(6, 0, [])]

                vals_to_create.append(
                    {
                        "name": anchor.name,
                        "resource_ids": target_res_cmds,
                        "role_id": anchor.role_id.id,
                        "company_id": rec.company_id.id,
                        "start_datetime": next_start_naive,
                        "end_datetime": next_end_naive,
                        "allocated_percentage": anchor.allocated_percentage,
                        "state": "1_draft",
                        "recurrency_id": rec.id,
                        "template_id": anchor.template_id.id,
                    }
                )
                last_end_utc = next_end_naive

            if vals_to_create:
                created = Slot.with_context(planning_skip_recurrency=True).create(vals_to_create)
                created_all |= created
            rec.last_generated_end_datetime = last_end_utc
        return created_all

    def _delete_slot(self, end_datetime):
        """Remove generated shifts strictly after ``end_datetime`` when shortening recurrence."""
        for rec in self:
            if not end_datetime:
                continue
            excess = rec.slot_ids.filtered(
                lambda s: s.start_datetime and s.start_datetime > end_datetime
            )
            if excess:
                excess.with_context(planning_skip_recurrency=True).unlink()
            remaining = rec.slot_ids.filtered("end_datetime").sorted("end_datetime")
            rec.last_generated_end_datetime = remaining[-1].end_datetime if remaining else False

    @api.model
    def _cron_schedule_next(self):
        """Weekly cron extending active recurrences within each company's horizon."""
        now = datetime.utcnow()
        for company in self.env["res.company"].search([]):
            months = max(1, company.planning_generation_interval or 6)
            target_horizon = now + relativedelta(months=months)
            recs = self.search(
                [
                    ("company_id", "=", company.id),
                    "|",
                    ("last_generated_end_datetime", "=", False),
                    ("last_generated_end_datetime", "<", target_horizon),
                ]
            )
            recs._repeat_slot()
        return True
