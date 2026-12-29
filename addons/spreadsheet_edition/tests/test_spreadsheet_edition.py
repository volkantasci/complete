# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import io
import json
import zipfile

import psycopg2
from odoo import Command
from odoo.addons.spreadsheet_edition.models.spreadsheet_mixin import (
    PUBLIC_COMMAND_PERMISSIONS,
    _strip_comments_from_commands_json,
    _strip_comments_from_json_data,
)
from odoo.exceptions import AccessError
from odoo.tests.common import HttpCase, TransactionCase, tagged
from odoo.tools import BinaryBytes


@tagged("post_install", "-at_install")
class TestSpreadsheetEditionCore(TransactionCase):
    def test_public_command_whitelist_blocks_odoo_data_commands(self):
        self.assertIn("UPDATE_CELL", PUBLIC_COMMAND_PERMISSIONS)
        self.assertIn("SET_FORMATTING", PUBLIC_COMMAND_PERMISSIONS)
        self.assertIn("CREATE_SHEET", PUBLIC_COMMAND_PERMISSIONS)
        for forbidden in (
            "ADD_PIVOT",
            "UPDATE_PIVOT",
            "INSERT_ODOO_LIST",
            "CREATE_CHART",
            "ADD_GLOBAL_FILTER",
            "ADD_COMMENT_THREAD",
            "EDIT_COMMENT_THREAD",
            "DELETE_COMMENT_THREAD",
        ):
            self.assertNotIn(forbidden, PUBLIC_COMMAND_PERMISSIONS)

    def test_comment_stripping_helpers(self):
        raw_wb = {
            "version": "19.1.0",
            "comments": {"sh1": {"A1": {"threadId": 42, "isResolved": False}}},
            "sheets": [
                {
                    "id": "sh1",
                    "name": "Sheet1",
                    "comments": {"B2": {"threadId": 99, "isResolved": True}},
                    "cells": {"A1": {"content": "Hello"}},
                }
            ],
        }
        cleaned = _strip_comments_from_json_data(raw_wb)
        self.assertNotIn("comments", cleaned)
        self.assertNotIn("comments", cleaned["sheets"][0])
        self.assertEqual(cleaned["sheets"][0]["cells"]["A1"]["content"], "Hello")

        raw_cmd = json.dumps(
            {
                "type": "REMOTE_REVISION",
                "commands": [
                    {"type": "UPDATE_CELL", "col": 0, "row": 0, "content": "42"},
                    {"type": "ADD_COMMENT_THREAD", "col": 0, "row": 0, "threadId": 5},
                ],
            }
        )
        cleaned_cmd = json.loads(_strip_comments_from_commands_json(raw_cmd))
        self.assertEqual(len(cleaned_cmd["commands"]), 1)
        self.assertEqual(cleaned_cmd["commands"][0]["type"], "UPDATE_CELL")

    def test_cell_thread_default_deny_for_basic_user(self):
        basic_user = self.env["res.users"].create(
            {
                "name": "Basic Spreadsheet User",
                "login": "basic_sp_user",
                "email": "basic_sp@example.com",
                "group_ids": [Command.set([self.env.ref("base.group_user").id])],
            }
        )
        thread = self.env["spreadsheet.cell.thread"].sudo().create({})
        # Without a concrete host model linked, basic internal users cannot read/write
        found = (
            self.env["spreadsheet.cell.thread"]
            .with_user(basic_user)
            .search([("id", "=", thread.id)])
        )
        self.assertFalse(found)
        with self.assertRaises(AccessError):
            self.env["spreadsheet.cell.thread"].with_user(basic_user).create({})

    def test_revision_unique_indexes_and_search_view_archs(self):
        rev1 = self.env["spreadsheet.revision"].create(
            {
                "res_model": "res.partner",
                "res_id": 999991,
                "commands": json.dumps({"type": "REMOTE_REVISION", "commands": []}),
                "revision_uuid": "rev-init-1",
                "author_id": self.env.uid,
            }
        )
        self.assertEqual(rev1.revision_uuid, "rev-init-1")
        # Duplicate initial revision for same (res_model, res_id) must fail unique index
        with self.assertRaises(psycopg2.IntegrityError):
            with self.env.cr.savepoint():
                self.env["spreadsheet.revision"].create(
                    {
                        "res_model": "res.partner",
                        "res_id": 999991,
                        "commands": json.dumps({"type": "REMOTE_REVISION", "commands": []}),
                        "revision_uuid": "rev-init-2",
                        "author_id": self.env.uid,
                    }
                )
        # Child revision linking to rev1 succeeds; second child with same parent fails
        rev2 = self.env["spreadsheet.revision"].create(
            {
                "res_model": "res.partner",
                "res_id": 999991,
                "commands": json.dumps({"type": "REMOTE_REVISION", "commands": []}),
                "revision_uuid": "rev-child-1",
                "parent_revision_id": rev1.id,
                "author_id": self.env.uid,
            }
        )
        self.assertEqual(rev2.parent_revision_id, rev1)
        with self.assertRaises(psycopg2.IntegrityError):
            with self.env.cr.savepoint():
                self.env["spreadsheet.revision"].create(
                    {
                        "res_model": "res.partner",
                        "res_id": 999991,
                        "commands": json.dumps({"type": "REMOTE_REVISION", "commands": []}),
                        "revision_uuid": "rev-child-2",
                        "parent_revision_id": rev1.id,
                        "author_id": self.env.uid,
                    }
                )
        # Search view archs helper returns valid XML arch for known action
        archs = self.env["spreadsheet.mixin"].get_search_view_archs(["base.action_partner_form"])
        self.assertIn("res.partner", archs)
        self.assertIn("<search", archs["res.partner"])


@tagged("post_install", "-at_install")
class TestSpreadsheetXlsxEndpoint(HttpCase):
    def test_xlsx_endpoint_permissions_and_image_resolution(self):
        # Create an image attachment with access token
        png_1x1 = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
            b"\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
        )
        att = self.env["ir.attachment"].create(
            {
                "name": "pixel.png",
                "raw": png_1x1,
                "mimetype": "image/png",
            }
        )
        token = att.generate_access_token()[0]
        files_payload = [
            {"path": "[Content_Types].xml", "content": "<Types/>"},
            {
                "path": "xl/media/image1.png",
                "imageSrc": f"/web/image/{att.id}?access_token={token}",
            },
        ]

        # Admin (has base.group_allow_export) gets valid zip containing resolved PNG bytes
        self.authenticate("admin", "admin")
        resp = self.url_open(
            "/spreadsheet/xlsx",
            data={
                "zip_name": "budget.xlsx",
                "files": json.dumps(files_payload),
                "csrf_token": self._get_csrf_token(),
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn("spreadsheetml.sheet", resp.headers.get("Content-Type", ""))
        with zipfile.ZipFile(io.BytesIO(resp.content), "r") as zf:
            self.assertIn("[Content_Types].xml", zf.namelist())
            self.assertIn("xl/media/image1.png", zf.namelist())
            self.assertEqual(zf.read("xl/media/image1.png"), png_1x1)

        # User WITHOUT base.group_allow_export is rejected with 403
        no_export_user = self.env["res.users"].create(
            {
                "name": "No Export User",
                "login": "no_export_sp",
                "password": "no_export_sp",
                "email": "no_export@example.com",
                "group_ids": [Command.set([self.env.ref("base.group_user").id])],
            }
        )
        no_export_user.write(
            {"group_ids": [Command.unlink(self.env.ref("base.group_allow_export").id)]}
        )
        self.authenticate("no_export_sp", "no_export_sp")
        resp_denied = self.url_open(
            "/spreadsheet/xlsx",
            data={
                "zip_name": "blocked.xlsx",
                "files": json.dumps(files_payload),
                "csrf_token": self._get_csrf_token(),
            },
        )
        self.assertEqual(resp_denied.status_code, 403)

    def _get_csrf_token(self):
        page = self.url_open("/odoo")
        text = page.text
        marker = 'csrf_token: "'
        idx = text.find(marker)
        if idx == -1:
            marker = '"csrf_token": "'
            idx = text.find(marker)
        if idx != -1:
            start = idx + len(marker)
            end = text.find('"', start)
            return text[start:end]
        return ""


@tagged("post_install", "-at_install")
class TestSpreadsheetDataRouteAndSnapshotFallback(HttpCase):
    def test_r23_archived_record_returns_404_on_data_route(self):
        if "spreadsheet.dashboard.share" not in self.env:
            self.skipTest("spreadsheet.dashboard.share is not installed")
        group = self.env["spreadsheet.dashboard.group"].create({"name": "R23 Section"})
        dashboard = self.env["spreadsheet.dashboard"].create(
            {
                "name": "R23 Dashboard",
                "dashboard_group_id": group.id,
            }
        )
        share = self.env["spreadsheet.dashboard.share"].create(
            {"dashboard_id": dashboard.id}
        )
        token = share.access_token
        self.authenticate("admin", "admin")
        active_resp = self.url_open(
            f"/spreadsheet/data/spreadsheet.dashboard.share/{share.id}/{token}"
        )
        self.assertEqual(active_resp.status_code, 200)
        self.assertIn("no-store", active_resp.headers.get("Cache-Control", ""))
        self.assertIn("application/json", active_resp.headers.get("Content-Type", ""))

        share.write({"active": False})
        archived_resp = self.url_open(
            f"/spreadsheet/data/spreadsheet.dashboard.share/{share.id}/{token}"
        )
        self.assertEqual(archived_resp.status_code, 404)
        # The shared access token route is also refused once archived.
        self.assertNotIn('"name"', archived_resp.text)

    def test_r24_missing_snapshot_file_falls_back_to_empty_object(self):
        if "spreadsheet.dashboard" not in self.env:
            self.skipTest("spreadsheet.dashboard is not installed")
        group = self.env["spreadsheet.dashboard.group"].create({"name": "R24 Section"})
        dashboard = self.env["spreadsheet.dashboard"].create(
            {
                "name": "R24 Dashboard",
                "dashboard_group_id": group.id,
            }
        )
        snapshot = {
            "version": "19.1.0",
            "revisionId": "rev-snap-r24",
            "sheets": [{"id": "Sheet1", "name": "Sheet1", "cells": {"A1": {"content": "Kept"}}}],
        }
        dashboard.write(
            {"spreadsheet_snapshot": BinaryBytes(json.dumps(snapshot).encode("utf-8"))}
        )
        dashboard.invalidate_recordset(["spreadsheet_snapshot"])
        self.assertTrue(dashboard.sudo().spreadsheet_snapshot)
        self.assertEqual(
            json.loads(dashboard._get_spreadsheet_serialized_snapshot())["revisionId"],
            "rev-snap-r24",
        )

        # Remove the attachment file from the filestore to simulate a missing file.
        attachment = (
            self.env["ir.attachment"]
            .sudo()
            .search(
                [
                    ("res_model", "=", "spreadsheet.dashboard"),
                    ("res_field", "=", "spreadsheet_snapshot"),
                    ("res_id", "=", dashboard.id),
                ],
                limit=1,
            )
        )
        self.assertTrue(attachment)
        self.env.cr.execute(
            "UPDATE ir_attachment SET store_fname = %s WHERE id = %s",
            ("missing/filestore/file.bin", attachment.id),
        )
        self.env.invalidate_all()
        raw = dashboard._get_spreadsheet_serialized_snapshot()
        self.assertEqual(raw, "{}")
        body = dashboard._get_serialized_spreadsheet_data_body()
        parsed = json.loads(body)
        self.assertEqual(parsed["data"], {})

        # With the snapshot attachment absent entirely, base spreadsheet data is used.
        attachment.unlink()
        dashboard.invalidate_recordset(["spreadsheet_snapshot"])
        body = dashboard._get_serialized_spreadsheet_data_body()
        parsed = json.loads(body)
        self.assertIn("data", parsed)
        self.assertIsInstance(parsed["data"], dict)
