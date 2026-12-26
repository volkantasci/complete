# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import html
import math
from datetime import datetime, time, timedelta

import pytz
from odoo import Command, _, api, fields, models
from odoo.addons.web_gantt.models.timeline_reschedule import LOOP_ERROR, PAST_ERROR
from odoo.exceptions import UserError
from odoo.tools import LazyTranslate
from odoo.tools.safe_eval import safe_eval

from .action_context import action_context_values

_pe_lt = LazyTranslate(__name__)

# Gantt row expansion windows per scale, in days around the requested start.
_EXPAND_WINDOW_DAYS = {
    'day': 15, 'week': 60, 'month': 180, 'quarter': 365, 'year': 730,
}

# Fallback duration of one half-day working cell when a task carries no hours.
_DEFAULT_CELL_HOURS = 4.0


class ProjectTask(models.Model):
    _inherit = 'project.task'

    # ------------------------------------------------------------------ fields

    planned_date_begin = fields.Datetime(
        string='Start date', store=True, tracking=True, copy=False,
        help='Planned start of the task. Together with the deadline it frames the '
             'working window used for capacity checks and scheduling.',
    )

    planned_date_start = fields.Datetime(
        string='Planned Date (start)', compute='_compute_planned_date_start',
        inverse='_inverse_planned_date_start', search='_search_planned_date_start',
        help='Calendar start of the task: the planned start when set, otherwise the deadline.',
    )

    allocated_hours = fields.Float(
        'Allocated Time', tracking=8, compute='_compute_allocated_hours',
        store=True, readonly=False,
        help='Working hours between the planned start and the deadline, computed from '
             'the assignee calendar or the company working schedule.',
    )

    display_warning_dependency_in_gantt = fields.Boolean(
        string='Show Dependency Warning in Gantt',
        compute='_compute_display_warning_dependency_in_gantt',
        help='Hides the dependency connectors of closed tasks on the Gantt view.',
    )

    planning_overlap = fields.Html(
        string='Planning Overlap', compute='_compute_planning_overlap',
        search='_search_planning_overlap',
        help='Warning shown when the planned windows of this task and another task of a '
             'shared assignee overlap beyond the available working hours.',
    )

    dependency_warning = fields.Html(
        string='Dependency Warning', compute='_compute_dependency_warning',
        search='_search_dependency_warning',
        help='Warning listing the blocking tasks whose deadline falls after the planned '
             'start of this task.',
    )

    user_names = fields.Char(
        string='Assignee Names', compute='_compute_user_names',
        help='Comma-separated list of the assignees, shown in the Task Map popups.',
    )

    # Group-expand hooks so Gantt rows cover every relevant value of the window.
    project_id = fields.Many2one(
        'project.project', string='Project',
        domain="['|', ('company_id', '=', False), ('company_id', '=?',  company_id)]",
        compute='_compute_project_id', store=True, precompute=True, recursive=True,
        readonly=False, index=True, tracking=4, change_default=True,
        group_expand='_group_expand_project_ids',
    )

    user_ids = fields.Many2many(
        'res.users', relation='project_task_user_rel', column1='task_id', column2='user_id',
        string='Assignees', context={'active_test': False}, tracking=3,
        default=lambda self: self._default_user_ids(),
        domain="['|', ('share', '=', False), ('id', 'in', project_sharing_portal_user_ids), "
               "('active', '=', True), '|', ('company_id', '=?', company_id), "
               "('company_ids', 'in', company_id)]",
        falsy_value_label=_pe_lt('👤 Unassigned'),
        group_expand='_group_expand_user_ids',
    )

    partner_id = fields.Many2one(
        'res.partner', string='Customer', recursive=True, tracking=10,
        compute='_compute_partner_id', store=True, readonly=False,
        index='btree_not_null',
        domain="['|', ('company_id', '=?', company_id), ('company_id', '=', False)]",
        group_expand='_group_expand_partner_ids',
    )

    _planned_window_check = models.Constraint(
        'CHECK (planned_date_begin <= date_deadline)',
        'The planned start of a task must not fall after its deadline.',
    )

    # ------------------------------------------------------------- portability

    @property
    def TASK_PORTAL_WRITABLE_FIELDS(self):
        return set(super().TASK_PORTAL_WRITABLE_FIELDS) | {'planned_date_begin'}

    @api.model
    def _get_template_default_context_whitelist(self):
        return super()._get_template_default_context_whitelist() + ['planned_date_begin']

    # ---------------------------------------------------------------- computes

    @api.depends('date_deadline', 'planned_date_begin')
    def _compute_planned_date_start(self):
        for task in self:
            begin = task.planned_date_begin
            task.planned_date_start = begin or task.date_deadline

    def _inverse_planned_date_start(self):
        for task in self:
            value = task.planned_date_start
            if task.planned_date_begin:
                task.planned_date_begin = value
            else:
                task.date_deadline = value

    def _search_planned_date_start(self, operator, value):
        return [
            '|',
            ('planned_date_begin', operator, value),
            ('date_deadline', operator, value),
        ]

    @api.depends('planned_date_begin', 'date_deadline', 'user_ids')
    def _compute_allocated_hours(self):
        for task in self:
            if not task.planned_date_begin or not task.date_deadline:
                task.allocated_hours = 0.0
                continue
            task.allocated_hours = round(task._get_planned_window_hours(), 2)

    def _get_planned_window_hours(self):
        """Working hours of the planned window, rounded to two decimals."""
        self.ensure_one()
        start = self.planned_date_begin
        stop = self.date_deadline
        if not start or not stop or stop <= start:
            return 0.0
        assignees = self.user_ids.filtered(lambda user: not user.share and user.active)
        if len(assignees) == 1:
            intervals = self._get_elevated_work_intervals(assignees, start, stop)
        else:
            intervals = self._get_company_work_intervals(start, stop)
        total = timedelta(0)
        for interval_start, interval_stop in intervals:
            total += interval_stop - interval_start
        return total.total_seconds() / 3600.0

    @staticmethod
    def _get_elevated_work_intervals(users, start, stop):
        """Valid work intervals of ``users``, the lookup itself elevated.

        Reading the employee contract and calendar records behind the lookup
        needs HR rights a planner may not hold: only that lookup runs with
        elevated access while the task and user reads around it keep the
        current user's rights. One user answers its own intervals; several
        users keep the instants every one of them can work.
        """
        users = users.sudo()
        if len(users) == 1:
            return users._get_valid_work_intervals(start, stop)
        shared = None
        for user in users:
            own = user._get_valid_work_intervals(start, stop)
            shared = own if shared is None else ProjectTask._intersect_intervals(shared, own)
        return shared or []

    def _get_company_work_intervals(self, start, stop):
        """Working intervals of the company schedule over the window."""
        self.ensure_one()
        calendar = (
            getattr(self.project_id, 'resource_calendar_id', False)
            or self.company_id.resource_calendar_id
            or self.env.company.resource_calendar_id
        )
        if not calendar:
            return [(start, stop)]
        user = self.env.user.sudo()
        return user._get_valid_work_intervals(start, stop, calendars=calendar)

    @api.depends('is_closed')
    def _compute_display_warning_dependency_in_gantt(self):
        for task in self:
            connectors = not task.is_closed
            task.display_warning_dependency_in_gantt = connectors

    @api.depends('user_ids.name')
    def _compute_user_names(self):
        for task in self:
            task.user_names = ', '.join(task.user_ids.mapped('name'))

    # ------------------------------------------------------------ group expand

    @api.model
    def _get_gantt_expand_window(self):
        """``(start, stop)`` instants bounding the Gantt row expansion.

        Anchored on the ``gantt_start_date`` context key when the client sent
        one, widened by one scale step on both sides; falls back on a recent
        window around the server's time.
        """
        context = self.env.context
        scale = context.get('gantt_scale') or 'month'
        span = timedelta(days=_EXPAND_WINDOW_DAYS.get(scale, 180))
        anchor = None
        raw = context.get('gantt_start_date')
        if raw:
            try:
                anchor = fields.Datetime.to_datetime(str(raw)[:19])
            except (TypeError, ValueError):
                anchor = None
        if not anchor:
            anchor = fields.Datetime.now()
        return anchor - span, anchor + span

    @api.model
    def _get_gantt_window_task_domain(self, domain):
        """Tasks touching the expansion window plus undated open project tasks."""
        win_start, win_stop = self._get_gantt_expand_window()
        return [
            *(domain or []),
            '|',
            '&', ('project_id', '!=', False),
            '|', '&', ('planned_date_begin', '=', False), ('date_deadline', '=', False),
            '&', ('planned_date_begin', '=', False), ('date_deadline', '>=', win_start),
            '&', ('planned_date_begin', '<=', win_stop), ('date_deadline', '>=', win_start),
        ]

    def _get_additional_users(self, domain):
        """Hook adding extra assignee rows (e.g. followers) to the Gantt expansion."""
        return self.env['res.users']

    @api.model
    def _group_expand_user_ids(self, values, domain):
        if not (self.env.context.get('read_group_expand')
                or self.env.context.get('gantt_start_date')):
            return values
        window_tasks = self.search(self._get_gantt_window_task_domain(domain))
        users = window_tasks.mapped('user_ids').filtered(
            lambda user: user.active and not user.share)
        users |= self.env.user
        users |= self._get_additional_users(domain)
        return (values | users).sorted(key=lambda user: (user.name or '').lower())

    @api.model
    def _group_expand_partner_ids(self, values, domain):
        if not (self.env.context.get('read_group_expand')
                or self.env.context.get('gantt_start_date')):
            return values
        window_tasks = self.search(self._get_gantt_window_task_domain(domain))
        partners = window_tasks.mapped('partner_id')
        return (values | partners).sorted(key=lambda partner: (partner.name or '').lower())

    @api.model
    def _group_expand_project_ids(self, values, domain):
        if not (self.env.context.get('read_group_expand')
                or self.env.context.get('gantt_start_date')):
            return values
        window_tasks = self.search(self._get_gantt_window_task_domain(domain))
        projects = window_tasks.mapped('project_id')
        return (values | projects).sorted(key=lambda project: (project.name or '').lower())

    # -------------------------------------------------------- overlap warnings

    @api.depends('planned_date_begin', 'date_deadline', 'user_ids', 'allocated_hours',
                 'is_closed', 'active', 'project_id')
    def _compute_planning_overlap(self):
        conflicting = self._find_planning_conflicts()
        for task in self:
            others = conflicting.get(task.id, [])
            task.planning_overlap = self._format_overlap_warning(task, others)

    def _find_planning_conflicts(self):
        """``{task_id: [conflicting task, ...]}`` over the whole candidate pool.

        Two open, active, project-linked tasks with hours and future deadlines
        conflict for a shared assignee when their windows intersect and the sum
        of their allocated hours exceeds the workable hours of that assignee
        over the combined envelope.
        """
        now = fields.Datetime.now()
        candidates = self.search([
            ('active', '=', True),
            ('is_closed', '=', False),
            ('project_id', '!=', False),
            ('allocated_hours', '>', 0),
            ('date_deadline', '>', now),
            ('planned_date_begin', '!=', False), ('date_deadline', '!=', False),
        ])
        by_user = {}
        for task in candidates:
            for user in task.user_ids:
                by_user.setdefault(user.id, []).append(task)
        conflicts = {}
        for user_id, users_tasks in by_user.items():
            self._mark_conflicting_cluster(users_tasks, conflicts, user_id)
        return conflicts

    def _mark_conflicting_cluster(self, tasks, conflicts, user_id):
        """Cluster time-overlapping tasks of one assignee and flag over-capacity ones."""
        ordered = sorted(tasks, key=lambda task: (task.planned_date_begin, task.id))
        cluster = []
        for task in ordered:
            if cluster and task.planned_date_begin >= max(
                    other.date_deadline for other in cluster):
                self._flag_cluster(cluster, conflicts, user_id)
                cluster = []
            cluster.append(task)
        self._flag_cluster(cluster, conflicts, user_id)

    def _flag_cluster(self, cluster, conflicts, user_id):
        if len(cluster) < 2:
            return
        start = min(task.planned_date_begin for task in cluster)
        stop = max(task.date_deadline for task in cluster)
        total = sum(task.allocated_hours for task in cluster)
        user = self.env['res.users'].browse(user_id).exists()
        available = sum(
            (interval_stop - interval_start).total_seconds() / 3600.0
            for interval_start, interval_stop in user._get_valid_work_intervals(start, stop)
        )
        if total <= available:
            return
        for task in cluster:
            others = [other for other in cluster if other.id != task.id]
            conflicts.setdefault(task.id, []).extend(others)

    def _format_overlap_warning(self, task, others):
        if not others:
            return False
        names = ', '.join(sorted({other.name for other in others}))
        assignees = ', '.join(sorted({user.name for user in task.user_ids})) or _('Unassigned')
        count = len({other.id for other in others})
        message = _(
            'The planned window overlaps %s other task(s) assigned to %s (%s); together '
            'they exceed the available working hours.'
        ) % (count, assignees, html.escape(names))
        return f'<div class="o_project_enterprise_overlap_warning">{message}</div>'

    def _search_planning_overlap(self, operator, value):
        truthy = value in (True, 'True', 'true', 1, '1')
        negated = operator.startswith('not ') or operator in ('!', '!=')
        # "has a warning" holds exactly when truthiness differs from negation
        conflict_ids = list(self._find_planning_conflicts().keys())
        if truthy != negated:
            return [('id', 'in', conflict_ids)]
        return [('id', 'not in', conflict_ids)]

    # ----------------------------------------------------- dependency warnings

    @api.depends('planned_date_begin', 'depend_on_ids', 'depend_on_ids.date_deadline',
                 'project_id.allow_task_dependencies', 'is_closed')
    def _compute_dependency_warning(self):
        for task in self:
            task.dependency_warning = task._format_dependency_warning(
                task._get_blocking_predecessors())

    def _get_blocking_predecessors(self):
        """Predecessors whose deadline falls after this task's planned start."""
        self.ensure_one()
        if not (self.planned_date_begin and self.project_id
                and self.project_id.allow_task_dependencies and not self.is_closed):
            return self.env['project.task']
        return self.depend_on_ids.filtered(
            lambda predecessor: predecessor.date_deadline
            and predecessor.date_deadline > self.planned_date_begin)

    def _format_dependency_warning(self, blockers):
        if not blockers:
            return False
        names = ', '.join(html.escape(blocker.name) for blocker in blockers.sorted('name'))
        message = _(
            'The planned start precedes the deadline of the blocking task(s): %s. '
            'Move this task later or revisit the dependency.'
        ) % names
        return f'<div class="o_project_enterprise_dependency_warning">{message}</div>'

    def _search_dependency_warning(self, operator, value):
        dependency_enabled = ('project_id.allow_task_dependencies', '=', True)
        planned = ('planned_date_begin', '!=', False)
        warned = self.search([planned, dependency_enabled]).filtered(
            lambda task: task._get_blocking_predecessors()).ids
        truthy = value in (True, 'True', 'true', 1, '1')
        negated = operator.startswith('not ') or operator in ('!', '!=')
        if truthy != negated:
            return [('id', 'in', warned)]
        return [('id', 'not in', warned)]

    # ------------------------------------------------------- lifecycle hooks

    def default_get(self, fields_list):
        vals = super().default_get(fields_list)
        if (self.env.context.get('use_working_schedule')
                and vals.get('planned_date_begin') and vals.get('date_deadline')):
            snapped = self._calculate_planned_dates(
                vals['planned_date_begin'], vals['date_deadline'])
            vals.update(snapped)
        return vals

    @api.onchange('date_deadline')
    def _onchange_planned_dates(self):
        if not self.date_deadline:
            self.planned_date_begin = False

    def _inverse_state(self):
        super()._inverse_state()
        future_canceled = self.filtered(
            lambda task: task.state == '1_canceled' and task.planned_date_begin
            and task.planned_date_begin > fields.Datetime.now())
        if future_canceled:
            future_canceled.write({
                'planned_date_begin': False,
                'date_deadline': False,
            })

    def write(self, vals):
        # R1: dropping the deadline always drops the planned start with it
        if 'date_deadline' in vals and not vals.get('date_deadline') \
                and 'planned_date_begin' not in vals:
            vals = {**vals, 'planned_date_begin': False}
        return super().write(vals)

    def copy_data(self, default=None):
        vals_list = super().copy_data(default=default)
        if self.env.context.get('convert_to_template'):
            for task, vals in zip(self, vals_list, strict=False):
                carried_begin = task.planned_date_begin
                vals['planned_date_begin'] = carried_begin
        elif self.env.context.get('copy_from_template') \
                and self.env.context.get('copy_from_project_template'):
            delta = self._get_template_shift_delta()
            if delta:
                for task, vals in zip(self, vals_list, strict=False):
                    shifted = self._shift_planned_span(task, delta)
                    vals.update(shifted)
        return vals_list

    def _get_template_shift_delta(self):
        """Timedelta between the target project start and the template one."""
        self.ensure_one()
        target = self.env['project.project'].browse(
            self.env.context.get('copy_from_project_template'))
        source_project = self.project_id
        if not (target and source_project and target.date_start and source_project.date_start):
            return timedelta(0)
        return target.date_start - source_project.date_start

    def _shift_planned_span(self, task, delta):
        """Shift a template task's planned span and snap it to working hours."""
        if not task.planned_date_begin or not task.date_deadline:
            return {}
        shifted_begin = task.planned_date_begin + delta
        shifted_stop = task.date_deadline + delta
        snapped = self._calculate_planned_dates(shifted_begin, shifted_stop)
        return snapped or {
            'planned_date_begin': shifted_begin,
            'date_deadline': shifted_stop,
        }

    # ------------------------------------------------------------ plain actions

    def action_unschedule_task(self):
        """Return the tasks to the unscheduled side panel of the Gantt."""
        self.write({'planned_date_begin': False, 'date_deadline': False})

    def action_fsm_view_overlapping_tasks(self):
        """Open the conflict Gantt on the assignees of this task."""
        self.ensure_one()
        action = self.env.ref('project.action_view_all_task').read()[0]
        action['view_id'] = self.env.ref(
            'project_enterprise.project_task_dependency_view_gantt').id
        action['domain'] = [('user_ids', 'in', self.user_ids.ids)]
        # The window action stores its context as a literal string; merge the
        # drilldown keys on top of the evaluated mapping, never on the raw text.
        context = action_context_values(action, record_id=self.id, uid=self.env.uid)
        context.update({
            'search_default_conflict_task': True, 'group_by': 'user_ids',
            'gantt_start_date': fields.Datetime.to_string(self.planned_date_begin)
            if self.planned_date_begin else False,
        })
        action['context'] = context
        return action

    def _extend_action_view_modes(self, action, modes=('gantt', 'map')):
        view_mode = action.get('view_mode') or ''
        available = view_mode.split(',') if view_mode else []
        for mode in modes:
            if mode not in available:
                available.append(mode)
        action['view_mode'] = ','.join(available)
        return action

    def action_dependent_tasks(self):
        return self._extend_action_view_modes(super().action_dependent_tasks())

    def action_recurring_tasks(self):
        return self._extend_action_view_modes(super().action_recurring_tasks())

    # -------------------------------------------------------- calendar planning

    def plan_task_in_calendar(self, vals):
        """Plan from a calendar drop: derive the deadline from allocated hours.

        A drop carrying hours extends the planned window over the working
        intervals of the assignees (company schedule when unassigned); a full-day
        drop aligns on the working start and stop hours of that day.
        """
        self.ensure_one()
        vals = dict(vals or {})
        begin = vals.get('planned_date_begin') or self.planned_date_begin
        if begin and not vals.get('date_deadline'):
            hours = vals.get('allocated_hours') or self.allocated_hours or 0.0
            if hours > 0:
                deadline = self._deadline_after_working_hours(begin, hours)
                if deadline:
                    vals['date_deadline'] = deadline
            elif self._is_full_day_drop(begin, vals.get('date_deadline')):
                aligned = self._align_day_to_working_hours(begin)
                if aligned:
                    vals.update(aligned)
        planned = super().plan_task_in_calendar(vals)
        return planned

    def _deadline_after_working_hours(self, begin, hours):
        """Instant ``hours`` of working time after ``begin`` for this task's people."""
        self.ensure_one()
        begin = fields.Datetime.to_datetime(begin)
        horizon = begin + timedelta(days=max(7, int(hours / 4) + 14))
        intervals = self._get_users_available_work_intervals(begin, horizon)
        remaining = timedelta(hours=hours)
        cursor = begin
        for interval_start, interval_stop in intervals:
            if interval_stop <= cursor:
                continue
            usable_start = max(interval_start, cursor)
            chunk = min(remaining, interval_stop - usable_start)
            cursor = usable_start + chunk
            remaining -= chunk
            if remaining <= timedelta(0):
                return cursor
        return False

    def _get_users_available_work_intervals(self, begin, horizon):
        self.ensure_one()
        assignees = self.user_ids.filtered(lambda user: not user.share and user.active)
        if len(assignees) == 1:
            return self._get_elevated_work_intervals(assignees, begin, horizon)
        if not assignees:
            return self._get_company_work_intervals(begin, horizon)
        # several assignees: keep the instants every one of them can work
        return self._get_elevated_work_intervals(assignees, begin, horizon)

    @staticmethod
    def _intersect_intervals(left, right):
        result = []
        i = j = 0
        while i < len(left) and j < len(right):
            start = max(left[i][0], right[j][0])
            stop = min(left[i][1], right[j][1])
            if stop > start:
                result.append((start, stop))
            if left[i][1] < right[j][1]:
                i += 1
            else:
                j += 1
        return result

    def _is_full_day_drop(self, begin, deadline):
        begin = fields.Datetime.to_datetime(begin)
        return bool(deadline) and begin.time() == time.min \
            and fields.Datetime.to_datetime(deadline).time() == time.min

    def _align_day_to_working_hours(self, begin):
        """Working start/stop of the day ``begin`` falls in, when any exist."""
        self.ensure_one()
        day = fields.Datetime.to_datetime(begin).replace(
            hour=0, minute=0, second=0, microsecond=0)
        intervals = self._get_users_available_work_intervals(
            day, day + timedelta(days=1))
        if not intervals:
            return False
        return {
            'planned_date_begin': intervals[0][0],
            'date_deadline': intervals[-1][1],
        }

    def _calculate_planned_dates(self, begin, deadline):
        """Snap a ``(begin, deadline)`` pair onto the working hours around it."""
        self.ensure_one()
        if not begin or not deadline:
            raise UserError(_(
                'Both the planned start and the deadline are required to compute the '
                'working schedule bounds.'))
        begin = fields.Datetime.to_datetime(begin)
        deadline = fields.Datetime.to_datetime(deadline)
        lookahead_end = deadline + timedelta(days=1)
        intervals = self._get_users_available_work_intervals(
            begin - timedelta(days=1), lookahead_end)
        snapped_begin = next(
            (interval_start for interval_start, _stop in intervals
             if interval_start >= begin),
            False)
        snapped_stop = False
        for _start, interval_stop in intervals:
            if interval_stop <= deadline:
                snapped_stop = interval_stop
        if not snapped_begin or not snapped_stop or snapped_stop <= snapped_begin:
            return {}
        return {'planned_date_begin': snapped_begin, 'date_deadline': snapped_stop}

    # ------------------------------------------------------- smart scheduling

    @api.model
    def schedule_tasks(self, task_ids, options=None):
        """Place unscheduled tasks over their assignees' working calendars.

        ``options`` keys: ``start`` (earliest instant), ``horizon_end`` (last
        instant to consider), ``earliest_starts`` ``{id: datetime}`` per-task
        floors, ``durations`` ``{id: hours}`` per-task overrides and ``user_id``
        forcing one assignee for the whole batch. Answers
        ``[warnings, old_vals_per_task_id]`` where ``warnings`` holds
        ``scheduled``, ``no_window`` id lists and human ``messages``, ready for
        the sticky notification of the Auto Plan dialog.
        """
        options = dict(options or {})
        tasks = self.browse(task_ids).exists()
        warnings, old_vals = self._scheduling(
            tasks,
            start=options.get('start'),
            horizon_end=options.get('horizon_end'),
            earliest_starts=options.get('earliest_starts') or {},
            durations=options.get('durations') or {},
            target_user_id=options.get('user_id'),
        )
        return [warnings, old_vals]

    def _scheduling(self, tasks, start=None, horizon_end=None, earliest_starts=None,
                    durations=None, target_user_id=None):
        """Topological placement engine shared by Auto Plan and template copies."""
        earliest_starts = {
            int(key): self._to_dt(value)
            for key, value in (earliest_starts or {}).items()
        }
        durations = {
            int(key): float(value) for key, value in (durations or {}).items()
        }
        now = fields.Datetime.now()
        anchor = self._to_dt(start) or now
        horizon = self._to_dt(horizon_end) or self._default_horizon_end(now)
        ordered = self._topological_order(tasks)
        assigned_spans = {}
        busy_by_user = {}
        old_vals = {}
        scheduled_ids = []
        no_window_ids = []
        messages = []
        for task in ordered:
            hours = durations.get(task.id) or task.allocated_hours or 0.0
            if hours <= 0:
                hours = self._default_cell_hours(task)
            floor = max(
                [anchor]
                + ([earliest_starts[task.id]] if task.id in earliest_starts else [])
                + [predecessor_floor for predecessor_floor in
                   self._predecessor_floors(task, assigned_spans)]
            )
            users = self._scheduling_users(task, target_user_id)
            placement = self._find_placement(task, users, hours, floor, horizon, busy_by_user)
            if not placement:
                no_window_ids.append(task.id)
                messages.append(_(
                    'No working slot before %s for "%s"; the task was left unscheduled.'
                ) % (fields.Date.to_string(horizon), task.name))
                continue
            begin, stop = placement
            old_vals[task.id] = {
                'planned_date_begin': fields.Datetime.to_string(task.planned_date_begin),
                'date_deadline': fields.Datetime.to_string(task.date_deadline),
                'allocated_hours': task.allocated_hours, 'user_ids': task.user_ids.ids,
            }
            write_vals = {'planned_date_begin': begin, 'date_deadline': stop}
            if target_user_id:
                write_vals['user_ids'] = [Command.set(users.ids)]
            task.write(write_vals)
            task.write({'allocated_hours': round(hours, 2)})
            assigned_spans[task.id] = (begin, stop)
            for user in users:
                busy_by_user.setdefault(user.id, []).append((begin, stop))
            scheduled_ids.append(task.id)
        warnings = {
            'scheduled': scheduled_ids,
            'no_window': no_window_ids,
            'messages': messages,
        }
        return warnings, old_vals

    @staticmethod
    def _to_dt(value):
        if not value:
            return False
        if isinstance(value, str):
            try:
                return fields.Datetime.to_datetime(value)
            except (TypeError, ValueError):
                return False
        return value

    @api.model
    def _default_horizon_end(self, now):
        """End of the calendar year following the current one."""
        return now.replace(year=now.year + 1, month=12, day=31,
                           hour=23, minute=59, second=59, microsecond=0)

    def _topological_order(self, tasks):
        """Deadline-first ordering, then Kahn topological sort on batch dependencies."""
        epoch = fields.Datetime.to_datetime('1970-01-01 00:00:00')
        remaining = {task.id: task for task in tasks}
        placed_ids = set()
        ordered = []

        def sort_key(task):
            try:
                priority = -int(task.priority or 0)
            except (TypeError, ValueError):
                priority = 0
            return (
                0 if task.date_deadline else 1,
                task.date_deadline or epoch,
                0 if task.allocated_hours > 0 else 1,
                priority,
                task.id,
            )

        while remaining:
            ready = [
                task for task in remaining.values()
                if all(dependency.id in placed_ids or dependency.id not in remaining
                       for dependency in task.depend_on_ids)
            ]
            if not ready:  # cycle inside the batch: release the lowest id to proceed
                ready = [min(remaining.values(), key=lambda task: task.id)]
            task = min(ready, key=sort_key)
            ordered.append(task)
            placed_ids.add(task.id)
            del remaining[task.id]
        return ordered

    def _predecessor_floors(self, task, assigned_spans):
        """Earliest instants imposed on ``task`` by its predecessors."""
        floors = []
        for predecessor in task.depend_on_ids:
            if predecessor.id in assigned_spans:
                floors.append(assigned_spans[predecessor.id][1])
            elif predecessor.date_deadline:
                floors.append(predecessor.date_deadline)
        return floors

    def _scheduling_users(self, task, target_user_id):
        if target_user_id:
            return self.env['res.users'].browse(target_user_id).exists()
        return task.user_ids.filtered(lambda user: not user.share and user.active)

    def _default_cell_hours(self, task):
        """Fallback duration: one half-day working cell (spec W1.3)."""
        return _DEFAULT_CELL_HOURS

    def _find_placement(self, task, users, hours, floor, horizon, busy_by_user):
        """First ``(begin, stop)`` window of ``hours`` free working time past ``floor``."""
        if users:
            intervals = None
            for user in users:
                own = user._get_valid_work_intervals(floor, horizon)
                intervals = own if intervals is None else self._intersect_intervals(intervals, own)
            for user in users:
                busy = list(busy_by_user.get(user.id, []))
                busy.extend(self._existing_busy_windows(user, floor, horizon))
                if busy:
                    intervals = self._subtract_pair_intervals(intervals or [], busy)
        else:
            intervals = task._get_company_work_intervals(floor, horizon)
        intervals = [(start, stop) for start, stop in (intervals or [])
                     if stop > max(start, floor)]
        remaining = timedelta(hours=hours)
        for interval_start, interval_stop in intervals:
            usable_start = max(interval_start, floor)
            chunk = min(remaining, interval_stop - usable_start)
            if chunk <= timedelta(0):
                continue
            stop = usable_start + chunk
            remaining -= chunk
            if remaining <= timedelta(0):
                return usable_start, stop
        return False

    def _existing_busy_windows(self, user, floor, horizon):
        """Planned windows this user already committed to inside the horizon."""
        busy_tasks = self.search([
            ('user_ids', 'in', user.ids),
            ('planned_date_begin', '!=', False), ('date_deadline', '!=', False),
            ('planned_date_begin', '<=', horizon),
            '|', ('date_deadline', '>=', floor), ('date_deadline', '=', False),
        ])
        return [(task.planned_date_begin, task.date_deadline) for task in busy_tasks]

    @staticmethod
    def _subtract_pair_intervals(intervals, holes):
        result = []
        for cur_start, cur_stop in intervals:
            pieces = [(cur_start, cur_stop)]
            for hole_start, hole_stop in holes:
                next_pieces = []
                for piece_start, piece_stop in pieces:
                    if hole_stop <= piece_start or hole_start >= piece_stop:
                        next_pieces.append((piece_start, piece_stop))
                        continue
                    if piece_start < hole_start:
                        next_pieces.append((piece_start, hole_start))
                    if hole_stop < piece_stop:
                        next_pieces.append((hole_stop, piece_stop))
                pieces = next_pieces
            result.extend(pieces)
        return result

    def action_rollback_auto_scheduling(self, old_vals_per_task_id):
        """Undo an Auto Plan batch: restore the exact previous values (W1.4)."""
        for key, old_values in (old_vals_per_task_id or {}).items():
            record = self.browse(int(key)).exists()
            if not record or not old_values:
                continue
            vals = {}
            for name, value in old_values.items():
                field = record._fields.get(name)
                if not field:
                    continue
                if field.type in ('many2many', 'one2many') and isinstance(value, list):
                    value = [Command.set(value)]
                elif field.type == 'datetime' and isinstance(value, str):
                    value = fields.Datetime.to_datetime(value) or False
                vals[name] = value
            record.write(vals)

    # ------------------------------------------------------ Gantt server hooks

    @api.model
    def web_gantt_write(self, ids, changes):
        """Guarded commit of a Gantt drag (``[API]`` compatibility entry point).

        Dragging a multi-assignee pill inside a single-assignee row must not
        silently drop the other teammates; such a write is refused with a clear
        message steering the user to the task form instead.
        """
        records = self.browse(ids).exists()
        changes = dict(changes or {})
        if 'user_ids' in changes:
            requested = self._extract_user_ids(changes['user_ids'])
            for task in records:
                if len(task.user_ids) > 1 and requested is not None \
                        and not requested.issuperset(task.user_ids.ids):
                    raise UserError(_(
                        '"%s" has several assignees; dropping some of them from the Gantt '
                        'row is not allowed. Open the task to change its team.'
                    ) % task.name)
        return records.write(changes)

    @staticmethod
    def _extract_user_ids(command_value):
        """Assignee ids carried by a write command list, when plainly readable."""
        if command_value is False:
            return set()
        ids = set()
        for command in command_value if isinstance(command_value, list) else [command_value]:
            if isinstance(command, int):
                ids.add(command)
            elif isinstance(command, (list, tuple)) and len(command) >= 3 \
                    and command[0] in (Command.set, Command.link, 6):
                ids.update(command[2])
            elif isinstance(command, (list, tuple)) and len(command) == 2 \
                    and command[0] in (Command.unlink, 3):
                continue
            else:
                return None
        return ids

    def _web_gantt_record_has_dependencies(self):
        return bool(self.allow_task_dependencies)

    def _web_gantt_reschedule_can_record_be_rescheduled(self, start_field, stop_field):
        # Closed tasks never take part in an automatic rescheduling (W2.2).
        if self.is_closed:
            return False
        return super()._web_gantt_reschedule_can_record_be_rescheduled(
            start_field, stop_field)

    def _web_gantt_reschedule_is_record_candidate(self, start_field, stop_field):
        if not self.allow_task_dependencies or self.is_closed:
            return False
        return super()._web_gantt_reschedule_is_record_candidate(start_field, stop_field)

    def _web_gantt_move_candidates(self, candidates, values, method, direction,
                                   dependency_field, inverted_field, start_field, stop_field):
        # The base engine hands over a plain post-order list; re-brand it as a
        # recordset so the enterprise guards can filter it.
        movable = self.browse([candidate.id for candidate in candidates]).filtered(
            lambda candidate: candidate.allow_task_dependencies and not candidate.is_closed)
        return super()._web_gantt_move_candidates(
            movable, values, method, direction, dependency_field, inverted_field,
            start_field, stop_field)

    @api.model
    def _web_gantt_get_reschedule_message_per_key(self, key, record=None):
        if key == PAST_ERROR:
            return _(
                'The dependents of "%s" could not follow: they would start in the past, '
                'so their dates were left untouched.'
            ) % (record.display_name if record else '')
        if key == LOOP_ERROR:
            return _('These task dependencies form a loop, so nothing was moved.')
        return super()._web_gantt_get_reschedule_message_per_key(key, record=record)

    @api.model
    @api.readonly
    def get_gantt_data(self, *args, **kwargs):
        """Adds the ``__default`` team totals to every progress-bar answer (R6)."""
        result = super().get_gantt_data(*args, **kwargs)
        bars = result.get('progress_bars') or {}
        for _field_name, by_value in bars.items():
            if not isinstance(by_value, dict):
                continue
            total_value = sum(
                entry.get('value', 0) for entry in by_value.values()
                if isinstance(entry, dict))
            total_max = sum(
                entry.get('max_value', 0) for entry in by_value.values()
                if isinstance(entry, dict))
            by_value['__default'] = {'value': total_value, 'max_value': total_max}
        result['progress_bars'] = bars
        return result

    @api.model
    def _gantt_unavailability(self, group_field, record_ids, period_start, period_stop,
                              scale_name):
        """Weekends, nights and leave of each assignee inside the visible period."""
        if group_field != 'user_ids' or not record_ids:
            return {}
        granularity_hours = 1 if scale_name in ('day', 'week') else 12
        users = self.env['res.users'].browse(record_ids).exists()
        users = users.filtered(lambda user: not user.share)
        answer = {}
        for user in users:
            workable = user._get_valid_work_intervals(period_start, period_stop)
            free = self._complement_intervals(workable, period_start, period_stop)
            periods = [
                {'start': fields.Datetime.to_string(
                    self._quantize(interval_start, granularity_hours, up=False)),
                 'stop': fields.Datetime.to_string(
                     self._quantize(interval_stop, granularity_hours, up=True))}
                for interval_start, interval_stop in free
            ]
            if periods:
                answer[str(user.id)] = periods
        return answer

    @staticmethod
    def _complement_intervals(workable, start, stop):
        """Times of ``[start, stop]`` not covered by the merged working intervals."""
        free = []
        cursor = start
        for work_start, work_stop in sorted(workable):
            if work_start > cursor:
                free.append((cursor, min(work_start, stop)))
            cursor = max(cursor, work_stop)
            if cursor >= stop:
                break
        if cursor < stop:
            free.append((cursor, stop))
        return [(free_start, free_stop) for free_start, free_stop in free
                if free_stop > free_start]

    @staticmethod
    def _quantize(instant, granularity_hours, up=False):
        step = timedelta(hours=granularity_hours)
        midnight = instant.replace(hour=0, minute=0, second=0, microsecond=0)
        units = (instant - midnight).total_seconds() / 3600.0 / granularity_hours
        rounded = math.ceil(units) if up else math.floor(units)
        return midnight + rounded * step

    @api.model
    def _gantt_progress_bar(self, group_field, record_ids, period_start, period_stop):
        if group_field != 'user_ids':
            return {}
        if not self.env.user.has_group('project.group_project_user'):
            return {}
        return self._gantt_progress_bar_user_ids(record_ids, period_start, period_stop)

    @api.model
    def _gantt_progress_bar_user_ids(self, record_ids, period_start, period_stop):
        """Prorated workload per assignee versus the workable hours of the period."""
        users = self.env['res.users'].browse(record_ids).exists()
        tasks = self.search([
            ('user_ids', 'in', users.ids),
            ('planned_date_begin', '!=', False), ('date_deadline', '!=', False),
            ('planned_date_begin', '<', period_stop),
            ('date_deadline', '>', period_start),
        ])
        answer = {}
        for user in users:
            capacity = sum(
                (stop - start).total_seconds() / 3600.0
                for start, stop in user._get_valid_work_intervals(period_start, period_stop))
            workload = 0.0
            for task in tasks.filtered(lambda t, u=user: u in t.user_ids):
                share = task.allocated_hours / max(len(task.user_ids), 1)
                workload += share * self._visible_share(task, period_start, period_stop, user)
            entry = {
                'value': round(workload, 2),
                'max_value': round(capacity, 2),
            }
            if entry['value'] > entry['max_value'] > 0:
                entry['warning'] = True
            answer[str(user.id)] = entry
        return answer

    def _visible_share(self, task, period_start, period_stop, user):
        """Fraction of the task window falling inside the visible period."""
        whole = (task.date_deadline - task.planned_date_begin).total_seconds()
        if whole <= 0:
            return 0.0
        visible_start = max(task.planned_date_begin, period_start)
        visible_stop = min(task.date_deadline, period_stop)
        if visible_stop <= visible_start:
            return 0.0
        return (visible_stop - visible_start).total_seconds() / whole

    # ------------------------------------------------------ header & printing

    @api.model
    def _get_gantt_task_domain(self):
        """Task domain the Gantt context asks the deadline markers to follow.

        The timeline passes the domain it shows under the ``task_domain``
        context key (a bare ``domain`` or ``active_domain`` key is accepted as
        well); the value may be a Python list or its literal string form.
        """
        context = self.env.context
        raw = None
        for key in ('task_domain', 'domain', 'active_domain'):
            if context.get(key) is not None:
                raw = context[key]
                break
        if not raw:
            return []
        if isinstance(raw, str):
            raw = safe_eval(raw)
        return list(raw)

    @api.model
    def get_all_deadlines(self):
        """Project spans and milestone deadlines backing the timeline header markers.

        When the view context carries a task domain, the projects are the ones
        of the matching tasks: the domain is run through the ORM query and the
        task project column is read off that query's own table, so a domain
        joining another table that also carries a ``project_id`` column (a
        parent-task condition, for instance) cannot make the column ambiguous.
        """
        domain = self._get_gantt_task_domain()
        project_domain = [('active', '=', True)]
        if domain:
            task_query = self._search(domain)
            project_domain.append(
                ('id', 'in', task_query.subselect(task_query.table['project_id'])))
        projects = self.env['project.project'].search(project_domain)
        milestones = self.env['project.milestone'].search([
            ('deadline', '!=', False),
            ('project_id', 'in', projects.ids),
        ])
        return {
            'projects': [{
                'id': project.id,
                'name': project.name,
                'date_start': fields.Date.to_string(project.date_start)
                if project.date_start else False,
                'date': fields.Date.to_string(project.date) if project.date else False,
            } for project in projects],
            'milestones': [{
                'id': milestone.id,
                'name': milestone.name,
                'project_id': milestone.project_id.id,
                'project_name': milestone.project_id.name,
                'deadline': fields.Date.to_string(milestone.deadline),
                'is_reached': bool(milestone.is_reached),
                'is_exceeded': bool(milestone.is_deadline_exceeded),
            } for milestone in milestones],
        }

    @api.model
    def action_print_tasks(self, start_datetime, stop_datetime, scale='month', domain=None):
        """Landscape week/month schedule PDF; ``False`` when nothing falls in range.

        The Day scale is refused: a single-day column grid carries no useful
        information, so the client hides Print there and this guard backs it up.
        """
        if scale not in ('week', 'month'):
            raise UserError(_(
                'The task schedule printout works on the week and month scales only.'))
        start_utc = fields.Datetime.to_datetime(start_datetime)
        stop_utc = fields.Datetime.to_datetime(stop_datetime)
        if not start_utc or not stop_utc or stop_utc < start_utc:
            raise UserError(_(
                'A valid start and stop range are required to print the task schedule.'))
        tasks = self.search([
            *(domain or []),
            ('planned_date_begin', '!=', False), ('date_deadline', '!=', False),
            ('planned_date_begin', '<=', stop_utc),
            ('date_deadline', '>=', start_utc),
        ])
        if not tasks:
            return False
        start_local = self._to_user_timezone(start_utc)
        stop_local = self._to_user_timezone(stop_utc)
        grid = self._build_schedule_grid(tasks, start_local, stop_local, scale)
        range_label = f'{start_local.date()} — {stop_local.date()}'
        action = self.env.ref('project_enterprise.report_tasks')
        return action.report_action(tasks, data={
            'grid': grid,
            'scale': scale,
            'range_label': range_label,
        })

    def _to_user_timezone(self, instant):
        tz_name = self.env.user.tz or self.env.context.get('tz') or 'UTC'
        try:
            timezone = pytz.timezone(tz_name)
        except pytz.UnknownTimeZoneError:
            timezone = pytz.utc
        aware = instant if instant.tzinfo else pytz.utc.localize(instant)
        return aware.astimezone(timezone).replace(tzinfo=None)

    def _build_schedule_grid(self, tasks, start_local, stop_local, scale):
        """Weekly bands of day cells holding the task chips of each local day."""
        first_day = start_local.date()
        last_day = stop_local.date()
        cursor = first_day - timedelta(days=first_day.weekday())  # back to Monday
        bands = []
        while cursor <= last_day:
            days = []
            for offset in range(7):
                day = cursor + timedelta(days=offset)
                day_start = datetime(day.year, day.month, day.day)
                day_stop = day_start + timedelta(days=1)
                day_tasks = []
                for task in tasks.filtered(
                        lambda t, d0=day_start, d1=day_stop:
                        d0 <= self._to_user_timezone(t.planned_date_begin) < d1
                        or d0 <= self._to_user_timezone(t.date_deadline) < d1):
                    day_tasks.append({
                        'id': task.id,
                        'name': task.name,
                        'customer': task.partner_id.name or '',
                        'assignees': task.user_names,
                        'coverage': round(self._day_coverage(task, day_start, day_stop), 2),
                        'full_day': self._covers_full_day(task, day_start, day_stop),
                    })
                days.append({
                    'date': fields.Date.to_string(day),
                    'label': day.strftime('%a %d'),
                    'is_outside_range': not (first_day <= day <= last_day),
                    'tasks': sorted(day_tasks, key=lambda item: item['name']),
                })
            band_label = cursor.strftime('%d %b %Y')
            if scale == 'month':
                mid_month = (cursor + timedelta(days=3)).strftime('%B %Y')
                day_part = cursor.strftime('%d %b')
                band_label = f'{mid_month} · {day_part}'
            bands.append({'label': band_label, 'days': days})
            cursor += timedelta(days=7)
        return {'scale': scale, 'bands': bands}

    def _day_coverage(self, task, day_start, day_stop):
        begin = self._to_user_timezone(task.planned_date_begin)
        stop = self._to_user_timezone(task.date_deadline)
        overlap = (min(stop, day_stop) - max(begin, day_start)).total_seconds()
        return max(0.0, min(1.0, overlap / (day_stop - day_start).total_seconds()))

    def _covers_full_day(self, task, day_start, day_stop):
        begin = self._to_user_timezone(task.planned_date_begin)
        stop = self._to_user_timezone(task.date_deadline)
        return begin <= day_start and stop >= day_stop