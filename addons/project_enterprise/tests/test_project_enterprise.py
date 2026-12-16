# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, timedelta

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase
from psycopg2 import errors as pg_errors


class TestProjectEnterpriseBase(TransactionCase):
    """Shared fixtures: a 40 h Mon-Fri calendar and helper builders."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.calendar = cls.env['resource.calendar'].create({
            'name': 'Project Enterprise Test 40h',
            'company_id': cls.env.company.id,
            'attendance_ids': [Command.clear()] + [Command.create({
                'dayofweek': str(day),
                'hour_from': 9.0,
                'hour_to': 17.0,
            }) for day in range(5)],
        })
        cls.env.company.resource_calendar_id = cls.calendar
        cls.project = cls.env['project.project'].create({
            'name': 'PE Test Project',
        })
        cls.dependencies_project = cls.env['project.project'].create({
            'name': 'PE Dependencies Project',
            'allow_task_dependencies': True,
        })
        # Real internal users: the test environment itself runs as an inactive
        # system account that must never play the role of an assignee.
        cls.assignee = cls.env['res.users'].create({
            'name': 'PE Assignee',
            'login': 'pe_assignee@example.com',
        })
        cls.colleague = cls.env['res.users'].create({
            'name': 'PE Colleague',
            'login': 'pe_colleague@example.com',
        })

    def _workday(self, offset_days, hour=9):
        """A future workday 09:00 anchor ``offset_days`` days ahead of today."""
        day = (fields.Date.context_today(self.env.user)
               + timedelta(days=offset_days))
        return datetime(day.year, day.month, day.day, hour, 0, 0)

    def _next_workdays(self, count, hour=9):
        """The next ``count`` upcoming Monday-to-Friday 09:00 anchors."""
        anchors = []
        offset = 1
        while len(anchors) < count:
            moment = self._workday(offset, hour)
            if moment.date().weekday() < 5:
                anchors.append(moment)
            offset += 1
        return anchors

    def _task(self, name, project=None, **vals):
        return self.env['project.task'].create({
            'name': name,
            'project_id': (project or self.project).id,
            **vals,
        })

    def _print_env(self):
        """Model recordset whose report_action skips the layout-configurator detour."""
        return self.env['project.task'].with_context(discard_logo_check=True)

    def _assert_between(self, moment, low, high):
        self.assertGreaterEqual(moment, low)
        self.assertLessEqual(moment, high)


class TestPlannedDates(TestProjectEnterpriseBase):
    """A2: database invariant, deadline clearing and cancellation cleanup."""

    def test_sql_check_rejects_later_start(self):
        task = self._task('Invalid Window', planned_date_begin=self._workday(3, 9),
                          date_deadline=self._workday(3, 17))
        with self.assertRaises(pg_errors.CheckViolation):
            with self.env.cr.savepoint():
                task.write({'planned_date_begin': self._workday(5, 9)})

    def test_clearing_deadline_clears_planned_start(self):
        task = self._task('Clear Me', planned_date_begin=self._workday(3, 9),
                          date_deadline=self._workday(3, 17))
        task.write({'date_deadline': False})
        self.assertFalse(task.planned_date_begin)
        self.assertFalse(task.date_deadline)

    def test_cancel_future_task_clears_both_dates(self):
        task = self._task('Future Cancel', planned_date_begin=self._workday(4, 9),
                          date_deadline=self._workday(4, 17))
        task.write({'state': '1_canceled'})
        self.assertFalse(task.planned_date_begin)
        self.assertFalse(task.date_deadline)

    def test_cancel_past_task_keeps_dates(self):
        past = fields.Datetime.now() - timedelta(days=3)
        task = self._task('Past Cancel', planned_date_begin=past,
                          date_deadline=past + timedelta(hours=8))
        task.write({'state': '1_canceled'})
        self.assertTrue(task.planned_date_begin)
        self.assertTrue(task.date_deadline)


class TestAllocatedHours(TestProjectEnterpriseBase):
    """A3: working-calendar hours, single assignee and company fallback."""

    def _thursday_anchor(self):
        offset = (3 - datetime.now().weekday()) % 7 or 7
        return self._workday(offset, 9)

    def test_single_assignee_excludes_weekend(self):
        thursday = self._thursday_anchor()
        monday = thursday + timedelta(days=4)
        task = self._task(
            'Span Week', user_ids=[Command.link(self.assignee.id)],
            planned_date_begin=thursday, date_deadline=monday,
        )
        # Thu 09:00 -> Mon 09:00: two full workdays, weekend excluded
        self.assertAlmostEqual(task.allocated_hours, 16.0, places=2)

    def test_multi_assignee_uses_company_calendar(self):
        monday, _tuesday, wednesday = self._next_workdays(3)
        task = self._task(
            'Two People',
            user_ids=[Command.link(self.assignee.id), Command.link(self.colleague.id)],
            planned_date_begin=monday, date_deadline=wednesday,
        )
        # Mon 09:00 -> Wed 09:00 across consecutive workdays: 8h + 8h
        self.assertAlmostEqual(task.allocated_hours, 16.0, places=2)

    def test_unassigned_task_uses_company_calendar(self):
        monday, tuesday = self._next_workdays(2)
        task = self._task(
            'Nobody', planned_date_begin=monday, date_deadline=tuesday,
        )
        self.assertAlmostEqual(task.allocated_hours, 8.0, places=2)


class TestPlanningOverlap(TestProjectEnterpriseBase):
    """A4: shared-assignee overload detection and its search."""

    def _conflicting_pair(self):
        day = self._next_workdays(1)[0]
        first = self._task(
            'Overload One', user_ids=[Command.link(self.assignee.id)],
            planned_date_begin=day,
            date_deadline=day + timedelta(hours=8))
        second = self._task(
            'Overload Two', user_ids=[Command.link(self.assignee.id)],
            planned_date_begin=day + timedelta(hours=1),
            date_deadline=day + timedelta(hours=9))
        return first, second

    def test_overlap_reported_for_both_tasks(self):
        first, second = self._conflicting_pair()
        for task in (first, second):
            self.assertTrue(task.planning_overlap, task.name)
            self.assertIn(self.assignee.name, task.planning_overlap)
        found = self.env['project.task'].search([('planning_overlap', '!=', False)])
        self.assertIn(first.id, found.ids)
        self.assertIn(second.id, found.ids)

    def test_closing_one_task_clears_the_other(self):
        first, second = self._conflicting_pair()
        first.write({'state': '1_done'})
        self.assertFalse(first.planning_overlap)
        self.assertFalse(second.planning_overlap)

    def test_moving_out_of_conflict_clears_warning(self):
        first, second = self._conflicting_pair()
        second.write({
            'planned_date_begin': self._workday(6, 9),
            'date_deadline': self._workday(6, 17),
        })
        self.assertFalse(second.planning_overlap)
        self.assertFalse(first.planning_overlap)


class TestDependencyWarning(TestProjectEnterpriseBase):
    """A5: predecessors ending after the planned start raise the warning."""

    def _dependent_pair(self):
        blocker = self._task('Blocker', project=self.dependencies_project,
                             date_deadline=self._workday(5, 12))
        blocked = self._task(
            'Blocked', project=self.dependencies_project,
            depend_on_ids=[Command.link(blocker.id)],
            planned_date_begin=self._workday(5, 9),
            date_deadline=self._workday(5, 17))
        return blocker, blocked

    def test_warning_names_the_blocker_and_is_searchable(self):
        blocker, blocked = self._dependent_pair()
        self.assertTrue(blocked.dependency_warning)
        self.assertIn(blocker.name, blocked.dependency_warning)
        found = self.env['project.task'].search([('dependency_warning', '!=', False)])
        self.assertIn(blocked.id, found.ids)
        self.assertNotIn(blocker.id, found.ids)

    def test_moving_after_the_deadline_clears_warning(self):
        _blocker, blocked = self._dependent_pair()
        blocked.write({
            'planned_date_begin': self._workday(5, 13),
            'date_deadline': self._workday(5, 17),
        })
        self.assertFalse(blocked.dependency_warning)

    def test_closed_task_has_no_dependency_warning(self):
        _blocker, blocked = self._dependent_pair()
        blocked.write({'state': '1_done'})
        self.assertFalse(blocked.dependency_warning)


class TestSmartScheduling(TestProjectEnterpriseBase):
    """A6: topological Auto Plan placement and its rollback."""

    def test_topological_placement_and_undo(self):
        monday_offset = (7 - datetime.now().weekday()) % 7 or 7
        anchor = self._workday(monday_offset, 9)
        busy = self._task(
            'Already Booked', user_ids=[Command.link(self.assignee.id)],
            planned_date_begin=anchor, date_deadline=anchor + timedelta(hours=8))
        first = self._task('Plan A', user_ids=[Command.link(self.assignee.id)])
        second = self._task(
            'Plan B', user_ids=[Command.link(self.assignee.id)],
            depend_on_ids=[Command.link(first.id)])
        third = self._task(
            'Plan C', user_ids=[Command.link(self.assignee.id)],
            depend_on_ids=[Command.link(second.id)])
        warnings, old_vals = self.env['project.task'].schedule_tasks(
            [first.id, second.id, third.id], {'start': anchor})
        self.assertEqual(len(warnings['scheduled']), 3)
        self.assertEqual(warnings['no_window'], [])
        ordered = [first, second, third]
        for task in ordered:
            task.invalidate_recordset()
            self.assertTrue(task.planned_date_begin, task.name)
            self.assertAlmostEqual(task.allocated_hours, 4.0, places=2)
        self.assertLess(first.planned_date_begin, second.planned_date_begin)
        self.assertLess(second.planned_date_begin, third.planned_date_begin)
        windows = sorted(
            [(task.planned_date_begin, task.date_deadline) for task in ordered]
            + [(busy.planned_date_begin, busy.date_deadline)]
        )
        for index, (_start, stop) in enumerate(windows):
            for other_start, _other_stop in windows[index + 1:]:
                self.assertLessEqual(stop, other_start, 'windows overlap')
        # Undo restores the unscheduled state exactly.
        self.env['project.task'].action_rollback_auto_scheduling(old_vals)
        for task in ordered:
            task.invalidate_recordset()
            self.assertFalse(task.planned_date_begin)
            self.assertFalse(task.date_deadline)


class TestDependencyRescheduling(TestProjectEnterpriseBase):
    """A7: Keep Buffer, Use Buffer, the past guard and closed-task immunity."""

    RELATION = ('depend_on_ids', 'dependent_ids')
    BOUNDS = ('planned_date_begin', 'date_deadline')

    def _future(self, day_offset, hour=9):
        return (fields.Datetime.now() + timedelta(days=day_offset)).replace(
            hour=hour, minute=0, second=0, microsecond=0)

    def _chain(self):
        predecessor = self._task(
            'Dep A', project=self.dependencies_project,
            planned_date_begin=self._future(2), date_deadline=self._future(2, 17))
        successor = self._task(
            'Dep B', project=self.dependencies_project,
            depend_on_ids=[Command.link(predecessor.id)],
            planned_date_begin=self._future(4), date_deadline=self._future(4, 17))
        return predecessor, successor

    def _reschedule(self, record, values, method):
        return self.env['project.task'].web_gantt_reschedule(
            values, method, [record.id], *self.RELATION, *self.BOUNDS)

    def test_keep_buffer_preserves_the_gap(self):
        predecessor, successor = self._chain()
        gap = successor.planned_date_begin - predecessor.date_deadline
        duration = successor.date_deadline - successor.planned_date_begin
        values = {
            'planned_date_begin': self._future(4),
            'date_deadline': self._future(4, 17),
        }
        answer = self._reschedule(predecessor, values, 'maintainBuffer')
        self.assertEqual(answer['type'], 'success')
        predecessor.invalidate_recordset()
        successor.invalidate_recordset()
        expected_start = predecessor.date_deadline + gap
        self.assertEqual(successor.planned_date_begin, expected_start)
        self.assertEqual(successor.date_deadline, expected_start + duration)

    def test_use_buffer_absorbs_a_one_day_shift(self):
        predecessor, successor = self._chain()
        before = (successor.planned_date_begin, successor.date_deadline)
        values = {
            'planned_date_begin': self._future(3),
            'date_deadline': self._future(3, 17),
        }
        answer = self._reschedule(predecessor, values, 'consumeBuffer')
        self.assertEqual(answer['type'], 'success')
        successor.invalidate_recordset()
        self.assertEqual(
            (successor.planned_date_begin, successor.date_deadline), before)

    def test_backward_move_into_the_past_is_refused(self):
        predecessor = self._task(
            'Guard B', project=self.dependencies_project,
            planned_date_begin=self._future(3), date_deadline=self._future(3, 17))
        follower = self._task(
            'Guard C', project=self.dependencies_project,
            depend_on_ids=[Command.link(predecessor.id)],
            planned_date_begin=self._future(10), date_deadline=self._future(10, 17))
        before = (predecessor.planned_date_begin, predecessor.date_deadline)
        follower_before = (follower.planned_date_begin, follower.date_deadline)
        values = {
            'planned_date_begin': fields.Datetime.now() + timedelta(hours=1),
            'date_deadline': fields.Datetime.now() + timedelta(hours=9),
        }
        answer = self._reschedule(follower, values, 'maintainBuffer')
        self.assertEqual(answer['type'], 'warning')
        self.assertIn('left untouched', answer['message'])
        predecessor.invalidate_recordset()
        follower.invalidate_recordset()
        # The refused transaction leaves every date exactly as it was.
        self.assertEqual(
            (predecessor.planned_date_begin, predecessor.date_deadline), before)
        self.assertEqual(
            (follower.planned_date_begin, follower.date_deadline), follower_before)

    def test_closed_dependents_are_never_moved(self):
        predecessor = self._task(
            'Closed B', project=self.dependencies_project,
            planned_date_begin=self._future(3), date_deadline=self._future(3, 17))
        predecessor.write({'state': '1_done'})
        closed_start = predecessor.planned_date_begin
        follower = self._task(
            'Closed C', project=self.dependencies_project,
            depend_on_ids=[Command.link(predecessor.id)],
            planned_date_begin=self._future(10), date_deadline=self._future(10, 17))
        values = {
            'planned_date_begin': fields.Datetime.now() + timedelta(hours=1),
            'date_deadline': fields.Datetime.now() + timedelta(hours=9),
        }
        answer = self._reschedule(follower, values, 'maintainBuffer')
        self.assertEqual(answer['type'], 'success')
        predecessor.invalidate_recordset()
        follower.invalidate_recordset()
        # The closed task stays put while the moved record commits its shift.
        self.assertEqual(predecessor.state, '1_done')
        self.assertEqual(predecessor.planned_date_begin, closed_start)
        self.assertEqual(follower.planned_date_begin, values['planned_date_begin'])


class TestTaskSchedulePrint(TestProjectEnterpriseBase):
    """A9: the landscape schedule PDF action and its empty-range contract."""

    def _mid_month_task(self):
        today = fields.Date.context_today(self.env.user)
        begin = datetime(today.year, today.month, 10, 9)
        return self._task(
            'Print Me', planned_date_begin=begin,
            date_deadline=begin + timedelta(hours=8))

    def _month_bounds(self):
        from calendar import monthrange
        today = fields.Date.context_today(self.env.user)
        first = datetime(today.year, today.month, 1)
        last_day = monthrange(today.year, today.month)[1]
        return first, datetime(today.year, today.month, last_day, 23, 59, 59)

    def test_month_scale_returns_grid_action(self):
        task = self._mid_month_task()
        start, stop = self._month_bounds()
        action = self._print_env().action_print_tasks(start, stop, 'month')
        self.assertTrue(action)
        self.assertEqual(action['type'], 'ir.actions.report')
        grid = action['data']['grid']
        self.assertEqual(grid['scale'], 'month')
        self.assertTrue(grid['bands'])
        chip_ids = {chip['id'] for band in grid['bands'] for day in band['days']
                    for chip in day['tasks']}
        self.assertIn(task.id, chip_ids)

    def test_week_scale_returns_grid_action(self):
        self._mid_month_task()
        start, stop = self._month_bounds()
        action = self._print_env().action_print_tasks(start, stop, 'week')
        self.assertTrue(action)
        self.assertEqual(action['data']['grid']['scale'], 'week')

    def test_empty_range_returns_false(self):
        self._mid_month_task()
        far_start = datetime(2999, 1, 1)
        far_stop = datetime(2999, 1, 31)
        self.assertFalse(
            self._print_env().action_print_tasks(far_start, far_stop, 'month'))

    def test_day_scale_is_refused(self):
        self._mid_month_task()
        start, _stop = self._month_bounds()
        with self.assertRaises(UserError):
            self._print_env().action_print_tasks(start, start, 'day')

    def test_schedule_template_renders_with_grid(self):
        task = self._mid_month_task()
        start, stop = self._month_bounds()
        action = self._print_env().action_print_tasks(start, stop, 'month')
        content, _fmt = self.env['ir.actions.report']._render_qweb_html(
            'project_enterprise.report_tasks',
            [task.id], data=action.get('data'))
        text = content.decode('utf-8') if isinstance(content, bytes) else content
        self.assertIn('Task Schedule', text)
        self.assertIn(task.name, text)


class TestViewCompilation(TestProjectEnterpriseBase):
    """Every enterprise view chain merges without XPath or validator errors."""

    def _combined_arch(self, model_name, view_type):
        result = self.env[model_name].get_views([(False, view_type)])
        return result['views'][view_type]['arch']

    def test_task_views_compile(self):
        for view_type in ('form', 'list', 'gantt', 'map', 'calendar', 'kanban',
                          'search'):
            with self.subTest(view_type=view_type):
                self.assertTrue(self._combined_arch('project.task', view_type))

    def test_project_views_compile(self):
        for view_type in ('form', 'list', 'kanban', 'gantt'):
            with self.subTest(view_type=view_type):
                self.assertTrue(self._combined_arch('project.project', view_type))


class TestEnterpriseApis(TestProjectEnterpriseBase):
    """Smoke coverage of the remaining [API] surface of the module."""

    def test_planned_date_start_proxy(self):
        begin = self._workday(2, 9)
        task = self._task('Proxy', planned_date_begin=begin,
                          date_deadline=self._workday(2, 17))
        self.assertEqual(task.planned_date_start, begin)
        found = self.env['project.task'].search([
            ('planned_date_start', '=', begin)])
        self.assertIn(task.id, found.ids)
        task.write({'planned_date_begin': False})
        self.assertTrue(task.date_deadline)
        self.assertEqual(task.planned_date_start, task.date_deadline)

    def test_user_names_lists_assignees(self):
        other = self.env['res.users'].create({
            'name': 'PE Named Colleague', 'login': 'pe_named_colleague@example.com',
        })
        task = self._task('Named', user_ids=[
            Command.link(self.env.user.id), Command.link(other.id)])
        self.assertIn(other.name, task.user_names)
        self.assertIn(self.env.user.name, task.user_names)

    def test_get_all_deadlines_payload(self):
        self.project.write({'date_start': fields.Date.context_today(self.env.user),
                           'date': fields.Date.context_today(self.env.user)
                           + timedelta(days=30)})
        milestone = self.env['project.milestone'].create({
            'name': 'PE Milestone',
            'project_id': self.project.id,
            'deadline': fields.Date.context_today(self.env.user) + timedelta(days=10),
        })
        payload = self.env['project.task'].get_all_deadlines()
        project_ids = {entry['id'] for entry in payload['projects']}
        self.assertIn(self.project.id, project_ids)
        milestone_entries = [entry for entry in payload['milestones']
                             if entry['id'] == milestone.id]
        self.assertEqual(len(milestone_entries), 1)
        self.assertEqual(milestone_entries[0]['project_name'], self.project.name)

    def test_web_gantt_write_protects_multi_assignee_rows(self):
        other = self.env['res.users'].create({
            'name': 'PE Third', 'login': 'pe_third@example.com',
        })
        task = self._task('Team Drag', user_ids=[
            Command.link(self.env.user.id), Command.link(other.id)])
        with self.assertRaises(UserError):
            self.env['project.task'].web_gantt_write(
                [task.id], {'user_ids': [Command.set([self.env.user.id])]})
        self.env['project.task'].web_gantt_write(
            [task.id], {'date_deadline': task.date_deadline or self._workday(2, 17)})
        self.assertIn(other.id, task.user_ids.ids)

    def test_group_expand_covers_window_users(self):
        colleague = self.env['res.users'].create({
            'name': 'PE Window', 'login': 'pe_window@example.com',
        })
        self._task('Windowed', user_ids=[Command.link(colleague.id)],
                   planned_date_begin=self._workday(2, 9),
                   date_deadline=self._workday(2, 17))
        expanded = self.env['project.task'].with_context(
            read_group_expand=True,
            gantt_start_date=fields.Datetime.to_string(
                fields.Datetime.now()),
        )._group_expand_user_ids(self.env['res.users'], [])
        self.assertIn(colleague.id, expanded.ids)
        self.assertIn(self.env.user.id, expanded.ids)


class TestActionContexts(TestProjectEnterpriseBase):
    """String-typed window action contexts must be evaluated before merging.

    ``ir.actions.act_window`` stores its context as a Python literal, so
    ``read()`` hands a string back; the enterprise drilldown actions used to
    unpack that string and crashed the live server on every click.
    """

    def test_overlap_drilldown_merges_a_string_context(self):
        window_action = self.env.ref('project.action_view_all_task')
        window_action.write({'context': "{'pe_probe': 'kept'}"})
        task = self._task(
            'Context Drilldown',
            planned_date_begin=self._workday(2, 9),
            date_deadline=self._workday(2, 17),
        )
        context = task.action_fsm_view_overlapping_tasks()['context']
        self.assertIsInstance(context, dict)
        self.assertEqual(context['pe_probe'], 'kept')
        self.assertTrue(context['search_default_conflict_task'])
        self.assertEqual(context['group_by'], 'user_ids')
        self.assertEqual(
            context['gantt_start_date'],
            fields.Datetime.to_string(task.planned_date_begin),
        )

    def test_view_tasks_merges_a_string_context(self):
        window_action = self.env.ref('project.act_project_project_2_project_task_all')
        window_action.write({'context': "{'pe_probe': 'kept'}"})
        context = self.project.action_view_tasks()['context']
        self.assertIsInstance(context, dict)
        self.assertEqual(context['pe_probe'], 'kept')
        self.assertEqual(context['default_project_id'], self.project.id)


class TestProjectGanttBars(TestProjectEnterpriseBase):
    """The project manager capacity bars of the Project Gantt."""

    def test_manager_bars_carry_workload_capacity_and_default(self):
        workdays = self._next_workdays(3, 9)
        day = workdays[1]
        self._task(
            'Managed Work',
            user_ids=[Command.link(self.assignee.id)],
            planned_date_begin=day,
            date_deadline=day + timedelta(hours=8),
        )
        period_start = workdays[0]
        period_stop = workdays[2] + timedelta(hours=8)
        bars = self.env['project.project']._gantt_progress_bar(
            'user_id', [self.assignee.id], period_start, period_stop)
        entry = bars[str(self.assignee.id)]
        # The whole 8 h task window sits inside the period and on one assignee.
        self.assertAlmostEqual(entry['value'], 8.0, places=1)
        # At least two of the three covered days are weekdays of the 40 h calendar.
        self.assertGreaterEqual(entry['max_value'], 16.0)
        self.assertIn('__default', bars)
        self.assertAlmostEqual(bars['__default']['value'], entry['value'], places=2)
        self.assertAlmostEqual(
            bars['__default']['max_value'], entry['max_value'], places=2)

    def test_other_group_fields_answer_nothing(self):
        self.assertEqual(
            self.env['project.project']._gantt_progress_bar(
                'partner_id', [self.assignee.id],
                fields.Datetime.now(), fields.Datetime.now() + timedelta(days=1)),
            {},
        )


def Command_link(value):
    from odoo import Command
    return Command.link(value)
