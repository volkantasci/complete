# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""On-demand browser screenshot of the 046 S4 Task Gantt surface.

Skipped unless PROJECT_GANTT_SCREENS is set.

Run on a database where ``project_enterprise`` is installed, with the screenshots folder
mounted::

    podman compose -f docker/compose.yaml run --rm -e PROJECT_GANTT_SCREENS=1 \
        -v ./.cache/project_gantt_screens:/mnt/shots odoo \
        odoo -d <db> -i project_enterprise --test-tags project_gantt_screens \
        --screenshots /mnt/shots --stop-after-init

Screen: 15 the Task Gantt on All Tasks, grouped by assignees, month scale.
"""
import base64
import json
import os
import pathlib
import unittest
from datetime import datetime, timedelta
from unittest import mock

import odoo
from odoo import Command, fields
from odoo.tests import HttpCase, tagged
from odoo.tests.common import ChromeBrowser

FLAG = "PROJECT_GANTT_SCREENS"
MARK = "PROJECT_GANTT_SHOT "
GANTT_URL = '/odoo/action-project.action_view_all_task?view_type=gantt'

READY_JS = '''
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const until = async (pred, what) => {
    for (let i = 0; i < 300; i++) {
        try { if (pred()) return; } catch (e) { /* not ready */ }
        await sleep(100);
    }
    throw new Error('timeout waiting for ' + what);
};
await until(() => document.querySelector('.o_tl_grid'), 'gantt grid');
await until(() => document.querySelectorAll('.o_tl_pill').length >= 2, 'task pills');
'''

SHOT_JS = '''
(async () => {
    __READY__
    await sleep(1200);
    console.log(__MARK__);
    await sleep(1500);
    console.log('test successful');
})().catch((e) => { console.error(e); throw e; });
'''


@tagged("-standard", "project_gantt_screens", "post_install", "-at_install")
class TestProjectGanttScreens(HttpCase):
    browser_size = "1600x900"

    @classmethod
    def setUpClass(cls):
        if not os.environ.get(FLAG):
            raise unittest.SkipTest(f"set {FLAG}=1 to capture screenshots")
        super().setUpClass()
        cls.admin = cls.env.ref("base.user_admin")
        cls.admin.write({"lang": "en_US", "tour_enabled": False})
        cls._prepare_data()

    @classmethod
    def _prepare_data(cls):
        env = cls.env
        today = fields.Date.context_today(env.user)
        start = today.replace(day=1)
        project = env['project.project'].create({
            'name': 'Warehouse Automation',
            'color': 3,
            'allow_task_dependencies': True,
        })
        project2 = env['project.project'].create({
            'name': 'Control Panel Upgrade',
            'color': 4,
            'allow_task_dependencies': True,
        })
        users = env['res.users'].create([
            {'name': 'Ada Lovelace', 'login': 'gantt_ada@example.com',
             'group_ids': [Command.set([env.ref('base.group_user').id])]},
            {'name': 'Grace Hopper', 'login': 'gantt_grace@example.com',
             'group_ids': [Command.set([env.ref('base.group_user').id])]},
        ])

        def task_day(offset, days, user_ids, name, target=None):
            day = start + timedelta(days=offset)
            begin = datetime(day.year, day.month, day.day, 9, 0)
            end = begin + timedelta(days=days)
            return env['project.task'].create({
                'name': name,
                'project_id': (target or project).id,
                'user_ids': [Command.set(user_ids)],
                'planned_date_begin': begin,
                'date_deadline': end.replace(hour=17),
            })

        first = task_day(2, 1, [users[0].id], 'Assemble conveyor')
        second = task_day(4, 2, [users[1].id], 'Wire control panel', target=project2)
        task_day(7, 2, [users[0].id, users[1].id], 'Commission line')
        task_day(10, 1, [], 'Install racking')
        second.write({'depend_on_ids': [Command.link(first.id)]})
        # Unscheduled tasks feed the side panel of the timeline.
        for index in range(3):
            env['project.task'].create({'name': f'Backlog task {index + 1}',
                                        'project_id': project.id})

    def test_15_task_gantt(self):
        folder = pathlib.Path(odoo.tools.config["screenshots"])
        folder.mkdir(parents=True, exist_ok=True)
        filename = '15-task-gantt.png'
        original = ChromeBrowser._handle_console

        def handle(browser, type=None, args=None, **kw):  # noqa: A002 - browser API name
            text = str(browser._from_remoteobject(args[0])) if args else ""
            if text.startswith(MARK):
                target = folder / text[len(MARK):].strip()
                future = browser._websocket_send("Page.captureScreenshot", with_future=True)

                def save(done, target=target):
                    target.write_bytes(base64.b64decode(done.result(timeout=0)["data"]))

                future.add_done_callback(save)
            return original(browser, type=type, args=args, **kw)

        code = (
            SHOT_JS.replace("__READY__", READY_JS)
            .replace("__MARK__", json.dumps(MARK + filename))
        )
        with mock.patch.object(ChromeBrowser, '_handle_console', handle):
            self.browser_js(
                GANTT_URL,
                code,
                login="admin",
                cookies={"cids": str(self.env.company.id)},
                timeout=120,
            )
        self.assertTrue((folder / filename).exists(), filename)
