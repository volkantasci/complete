# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json

from odoo import Command
from odoo.addons.spreadsheet_edition.models.spreadsheet_mixin import _decode_binary_text
from odoo.tests import TransactionCase, tagged

_DOC_MODEL = "documents.document"
_BOARD_MODEL = "spreadsheet.dashboard"
_SECTION_MODEL = "spreadsheet.dashboard.group"
_THREAD_MODEL = "spreadsheet.cell.thread"
_WIZ_MODEL = "spreadsheet.document.to.dashboard"


@tagged("post_install", "-at_install")
class TestSpreadsheetDashboardDocuments(TransactionCase):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        grp_base = cls.env.ref("base.group_user")
        grp_doc = cls.env.ref("documents.group_documents_user")
        grp_dash = cls.env.ref("spreadsheet_dashboard.group_dashboard_manager")
        cls.editor_user = cls.env["res.users"].create(
            {
                "name": "Hakan Director",
                "login": "hakan_dir_e2b",
                "email": "hakan.d@example.invalid",
                "group_ids": [Command.set([grp_base.id, grp_doc.id, grp_dash.id])],
            }
        )
        cls.viewer_user = cls.env["res.users"].create(
            {
                "name": "Lina Member",
                "login": "lina_mem_e2b",
                "email": "lina.m@example.invalid",
                "group_ids": [Command.set([grp_base.id, grp_doc.id])],
            }
        )
        cls.section = cls.env[_SECTION_MODEL].search([], limit=1) or cls.env[_SECTION_MODEL].create(
            {"name": "Executive KPIs"}
        )

    def test_a11_promote_to_dashboard_transfers_threads_and_archives(self) -> None:
        mod = (
            self.env["ir.module.module"]
            .sudo()
            .search([("name", "=", "spreadsheet_dashboard_documents")])
        )
        self.assertEqual(mod.state, "installed")
        self.assertFalse(mod.application)

        workbook = {
            "version": "19.1.0",
            "revisionId": "START_REVISION",
            "sheets": [
                {
                    "id": "kpi-sheet",
                    "name": "Summary",
                    "colNumber": 26,
                    "rowNumber": 100,
                    "cells": {"A1": "ARR", "B1": "1250000"},
                    "comments": {"A1": {"threadId": 1, "isResolved": False}},
                }
            ],
        }
        source = self.env[_DOC_MODEL].create(
            {
                "name": "Executive Revenue View",
                "handler": "spreadsheet",
                "access_internal": "edit",
                "spreadsheet_data": json.dumps(workbook),
            }
        )
        thread = self.env[_THREAD_MODEL].create({"document_id": source.id})
        self.assertEqual(thread.document_id, source)

        meta_mgr = source.with_user(self.editor_user)._get_spreadsheet_metadata()
        self.assertTrue(meta_mgr["can_add_to_dashboard"])
        meta_plain = source.with_user(self.viewer_user)._get_spreadsheet_metadata()
        self.assertFalse(meta_plain["can_add_to_dashboard"])

        wizard = (
            self.env[_WIZ_MODEL]
            .with_user(self.editor_user)
            .create(
                {
                    "document_id": source.id,
                    "dashboard_group_id": self.section.id,
                    "spreadsheet_data": json.dumps(workbook),
                }
            )
        )
        self.assertEqual(wizard.name, "Executive Revenue View")
        wizard.name = "Board Revenue Dashboard"
        result = wizard.create_dashboard()
        self.assertEqual(result["tag"], "action_spreadsheet_dashboard")
        self.assertEqual(result["target"], "main")
        board_id = result["params"]["dashboard_id"]
        board = self.env[_BOARD_MODEL].browse(board_id)
        self.assertTrue(board.exists())
        self.assertEqual(board.name, "Board Revenue Dashboard")
        self.assertEqual(board.dashboard_group_id, self.section)
        stored_json = json.loads(_decode_binary_text(board.spreadsheet_binary_data))
        self.assertEqual(stored_json["sheets"][0]["cells"]["A1"], "ARR")

        thread.invalidate_recordset(["document_id", "dashboard_id"])
        self.assertFalse(thread.document_id)
        self.assertEqual(thread.dashboard_id, board)
        self.assertNotIn("comments", json.loads(source.sudo().spreadsheet_data)["sheets"][0])
        self.assertFalse(source.active)
