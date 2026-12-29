# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64
import io
import json
import uuid
import zipfile
from datetime import timedelta

import psycopg2
from odoo import Command
from odoo import fields as of
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import HttpCase, tagged
from odoo.tools import BinaryBytes, mute_logger

_DOC_MODEL = "documents.document"
_ACCESS_MODEL = "documents.access"
_TPL_MODEL = "spreadsheet.template"
_CONTRIB_MODEL = "spreadsheet.contributor"
_THREAD_MODEL = "spreadsheet.cell.thread"
_SAVE_WIZ = "save.spreadsheet.template"
_IMPORT_WIZ = "documents.import.to.spreadsheet"
_OSHEET_MIME = "application/o-spreadsheet"
_XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

_TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAADklEQVQI12NgYGBgAAABAAH8k6/9AAAAAElFTkSuQmCC"
)


def _sample_workbook(title: str = "Plan", with_comment: bool = False) -> dict:
    sheet = {
        "id": "sheet-main-1",
        "name": title,
        "colNumber": 26,
        "rowNumber": 100,
        "cells": {"A1": "Region", "B1": "Revenue", "A2": "North", "B2": "4200"},
    }
    if with_comment:
        sheet["comments"] = {"A1": {"threadId": 99, "isResolved": False}}
    return {
        "version": "19.1.0",
        "revisionId": "START_REVISION",
        "sheets": [sheet],
    }


def _build_xlsx_archive(
    sheet_count: int = 2, include_image: bool = True, extra_file: str = ""
) -> bytes:
    buf = io.BytesIO()
    overrides = []
    rels = []
    sheet_tags = []
    for idx in range(1, sheet_count + 1):
        overrides.append(
            f'<Override PartName="/xl/worksheets/sheet{idx}.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.'
            'spreadsheetml.worksheet+xml"/>'
        )
        rels.append(
            f'<Relationship Id="rId{idx}" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
            f'Target="worksheets/sheet{idx}.xml"/>'
        )
        sheet_tags.append(f'<sheet name="Tab{idx}" sheetId="{idx}" r:id="rId{idx}"/>')
    ct_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" '
        'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Default Extension="png" ContentType="image/png"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        + "".join(overrides)
        + "</Types>"
    )
    wb_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f"<sheets>{''.join(sheet_tags)}</sheets></workbook>"
    )
    rels_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        + "".join(rels)
        + "</Relationships>"
    )
    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>Hello</t></is></c></row></sheetData>'
        "</worksheet>"
    )
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", ct_xml)
        zf.writestr("xl/workbook.xml", wb_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", rels_xml)
        for idx in range(1, sheet_count + 1):
            zf.writestr(f"xl/worksheets/sheet{idx}.xml", sheet_xml)
        if include_image:
            zf.writestr("xl/media/image1.png", _TINY_PNG)
        if extra_file:
            zf.writestr(extra_file, b"ignored-binary-blob")
    return buf.getvalue()


@tagged("post_install", "-at_install")
class TestDocumentsSpreadsheetSuite(HttpCase):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        grp_user = cls.env.ref("documents.group_documents_user")
        grp_mgr = cls.env.ref("documents.group_documents_manager")
        grp_portal = cls.env.ref("base.group_portal")
        grp_extra = cls.env["res.groups"].create({"name": "Sheet Restricted Audience"})
        cls.grp_extra = grp_extra

        cls.doc_user_a = cls.env["res.users"].create(
            {
                "name": "Nadia Planner",
                "login": "nadia_planner_e2b",
                "email": "nadia.planner@example.invalid",
                "group_ids": [Command.set([cls.env.ref("base.group_user").id, grp_user.id])],
            }
        )
        cls.doc_user_b = cls.env["res.users"].create(
            {
                "name": "Tariq Analyst",
                "login": "tariq_analyst_e2b",
                "email": "tariq.analyst@example.invalid",
                "group_ids": [Command.set([cls.env.ref("base.group_user").id, grp_user.id])],
            }
        )
        cls.doc_manager = cls.env["res.users"].create(
            {
                "name": "Selin Lead",
                "login": "selin_lead_e2b",
                "email": "selin.lead@example.invalid",
                "group_ids": [Command.set([cls.env.ref("base.group_user").id, grp_mgr.id])],
            }
        )
        cls.portal_user = cls.env["res.users"].create(
            {
                "name": "External Guest",
                "login": "external_guest_e2b",
                "email": "guest.e2b@example.invalid",
                "group_ids": [Command.set([grp_portal.id])],
            }
        )
        cls.work_folder = cls.env[_DOC_MODEL].create(
            {
                "name": "Finance Forecasts E2b",
                "type": "folder",
                "access_internal": "edit",
                "access_via_link": "none",
                "owner_id": False,
            }
        )
        cls.readonly_folder = cls.env[_DOC_MODEL].create(
            {
                "name": "Board Archive ReadOnly",
                "type": "folder",
                "access_internal": "view",
                "access_via_link": "none",
                "owner_id": False,
            }
        )

    def test_a1_auto_install_and_no_standalone_app(self) -> None:
        mod = self.env["ir.module.module"].sudo().search([("name", "=", "documents_spreadsheet")])
        self.assertEqual(mod.state, "installed")
        self.assertFalse(mod.application)
        selector_models = (
            self.env["spreadsheet.mixin"]
            .with_user(self.doc_user_a)
            .get_selector_spreadsheet_models()
        )
        self.assertTrue(selector_models)
        self.assertEqual(selector_models[0]["model"], _DOC_MODEL)
        self.assertEqual(selector_models[0]["sequence"], 0)
        self.assertTrue(selector_models[0]["allow_create"])

    def test_a2_blank_and_template_creation_locale_sync(self) -> None:
        doc_env = self.env[_DOC_MODEL].with_user(self.doc_user_a)
        blank = doc_env.create(
            {
                "name": "Quarterly Ledger.xlsx",
                "handler": "spreadsheet",
                "folder_id": self.work_folder.id,
            }
        )
        self.assertEqual(blank.mimetype, _OSHEET_MIME)
        self.assertFalse(blank.file_extension)
        self.assertEqual(blank.spreadsheet_data, "{}")
        self.assertFalse(blank._has_versioning())
        self.assertTrue(blank._get_spreadsheet_data_hash())
        self.assertEqual(blank._get_writable_rec_name_field(), "name")
        self.assertEqual(blank._get_writable_record_name_field(), "name")
        contrib = self.env[_CONTRIB_MODEL].search(
            [("document_id", "=", blank.id), ("user_id", "=", self.doc_user_a.id)]
        )
        self.assertEqual(len(contrib), 1)

        # Save template containing comment metadata and a revision containing a comment command
        tpl_payload = _sample_workbook("Budget", with_comment=True)
        tpl = (
            self.env[_TPL_MODEL]
            .with_user(self.doc_user_a)
            .create(
                {
                    "name": "Annual Operating Plan",
                    "spreadsheet_binary_data": BinaryBytes(json.dumps(tpl_payload).encode("utf-8")),
                }
            )
        )
        self.assertEqual(tpl.file_name, "Annual Operating Plan.osheet.json")
        self.env["spreadsheet.revision"].sudo().create(
            {
                "res_model": _TPL_MODEL,
                "res_id": tpl.id,
                "revision_uuid": "rev-tpl-1",
                "author_id": self.doc_user_a.id,
                "commands": json.dumps(
                    {
                        "type": "REMOTE_REVISION",
                        "serverRevisionId": "START_REVISION",
                        "nextRevisionId": "rev-tpl-1",
                        "commands": [
                            {
                                "type": "UPDATE_CELL",
                                "sheetId": "sheet-main-1",
                                "col": 0,
                                "row": 2,
                                "content": "South",
                            },
                            {
                                "type": "ADD_COMMENT_THREAD",
                                "sheetId": "sheet-main-1",
                                "col": 0,
                                "row": 0,
                                "threadId": 99,
                            },
                        ],
                    }
                ),
            }
        )
        action = tpl.action_create_spreadsheet(vals={"folder_id": self.work_folder.id})
        self.assertEqual(action["tag"], "action_open_spreadsheet")
        self.assertTrue(action["params"].get("is_new_spreadsheet"))
        created = self.env[_DOC_MODEL].browse(action["params"]["spreadsheet_id"])
        loaded_json = json.loads(created.spreadsheet_data)
        self.assertNotIn("comments", loaded_json["sheets"][0])
        revs = (
            self.env["spreadsheet.revision"]
            .sudo()
            .search([("res_model", "=", _DOC_MODEL), ("res_id", "=", created.id)], order="id asc")
        )
        cmd_types = [
            c.get("type") for rev in revs for c in json.loads(rev.commands).get("commands", [])
        ]
        self.assertIn("UPDATE_CELL", cmd_types)
        self.assertIn("UPDATE_LOCALE", cmd_types)
        self.assertNotIn("ADD_COMMENT_THREAD", cmd_types)

    def test_a3_contributors_ranking_and_trash_guard(self) -> None:
        env_a = self.env[_DOC_MODEL].with_user(self.doc_user_a)
        sheet_old = env_a.create(
            {
                "name": "Older Sheet E2b",
                "handler": "spreadsheet",
                "folder_id": self.work_folder.id,
                "spreadsheet_data": json.dumps(_sample_workbook("Old")),
            }
        )
        sheet_new = env_a.create(
            {
                "name": "Active Sheet E2b",
                "handler": "spreadsheet",
                "folder_id": self.work_folder.id,
                "spreadsheet_data": json.dumps(_sample_workbook("New")),
            }
        )
        # Backdate sheet_new contributor for user A so updating sheet_old puts sheet_old first
        now = of.Datetime.now()
        self.env[_CONTRIB_MODEL].sudo().search(
            [("document_id", "=", sheet_new.id), ("user_id", "=", self.doc_user_a.id)]
        ).write({"last_update_date": now - timedelta(hours=4)})
        self.env[_CONTRIB_MODEL].sudo().search(
            [("document_id", "=", sheet_old.id), ("user_id", "=", self.doc_user_a.id)]
        ).write({"last_update_date": now})

        listed = env_a.get_spreadsheets(domain=[("id", "in", [sheet_old.id, sheet_new.id])])
        self.assertEqual(listed["total"], 2)
        self.assertEqual([r["id"] for r in listed["records"]], [sheet_old.id, sheet_new.id])

        # User B reads serialized body -> recorded as contributor
        body = sheet_new.with_user(self.doc_user_b)._get_serialized_spreadsheet_data_body()
        self.assertIn("Active Sheet E2b", body)
        self.assertTrue(
            self.env[_CONTRIB_MODEL].search(
                [("document_id", "=", sheet_new.id), ("user_id", "=", self.doc_user_b.id)]
            )
        )

        # Archiving blocks collaborative mutations and version restore, allowing presence
        rev_uuid = str(uuid.uuid4())
        ok = sheet_new._dispatch_spreadsheet_message(
            {
                "type": "REMOTE_REVISION",
                "version": 1,
                "serverRevisionId": "START_REVISION",
                "nextRevisionId": rev_uuid,
                "commands": [
                    {
                        "type": "UPDATE_CELL",
                        "sheetId": "sheet-main-1",
                        "col": 0,
                        "row": 5,
                        "content": "East",
                    }
                ],
            }
        )
        self.assertTrue(ok)
        rev_rec = (
            self.env["spreadsheet.revision"]
            .sudo()
            .search([("revision_uuid", "=", rev_uuid)], limit=1)
        )
        sheet_new.action_archive()
        self.assertTrue(
            sheet_new._dispatch_spreadsheet_message({"type": "CLIENT_MOVED", "clientId": "c1"})
        )
        with self.assertRaises(UserError):
            sheet_new._dispatch_spreadsheet_message(
                {
                    "type": "REMOTE_REVISION",
                    "version": 1,
                    "serverRevisionId": rev_uuid,
                    "nextRevisionId": str(uuid.uuid4()),
                    "commands": [],
                }
            )
        with self.assertRaises(UserError):
            sheet_new.restore_spreadsheet_version(rev_rec.id, _sample_workbook("Restored"))
        sheet_new.action_unarchive()
        self.assertFalse(sheet_new._get_spreadsheet_metadata()["is_archived"])

    def test_a4_save_as_template_and_rbac(self) -> None:
        wiz = (
            self.env[_SAVE_WIZ]
            .with_user(self.doc_user_a)
            .create(
                {
                    "template_name": "Forecast Blueprint",
                    "spreadsheet_binary_data": BinaryBytes(
                        json.dumps(_sample_workbook("Blue", with_comment=True)).encode("utf-8")
                    ),
                }
            )
        )
        notif = wiz.save_template()
        self.assertEqual(notif["tag"], "display_notification")
        self.assertEqual(notif["params"]["type"], "info")
        self.assertFalse(notif["params"]["sticky"])

        tpl = self.env[_TPL_MODEL].sudo().search([("name", "=", "Forecast Blueprint")], limit=1)
        self.assertTrue(tpl)
        self.assertIn(self.env.ref("base.group_user"), tpl.group_ids)
        self.assertNotIn("comments", json.loads(tpl.spreadsheet_data)["sheets"][0])

        # Restrict template to extra group: User B blocked, creator updates, manager has full CRUD
        tpl.with_user(self.doc_user_a).write({"group_ids": [Command.set([self.grp_extra.id])]})
        self.assertFalse(
            self.env[_TPL_MODEL].with_user(self.doc_user_b).search([("id", "=", tpl.id)])
        )
        tpl.with_user(self.doc_manager).write({"name": "Forecast Blueprint v2"})
        self.assertEqual(tpl.sudo().name, "Forecast Blueprint v2")

        my_menu = self.env.ref("documents_spreadsheet.menu_technical_my_spreadsheet_template")
        self.assertNotIn(
            my_menu.id, self.env["ir.ui.menu"].with_user(self.doc_user_a)._load_menus_blacklist()
        )
        self.assertIn(
            my_menu.id, self.env["ir.ui.menu"].with_user(self.doc_manager)._load_menus_blacklist()
        )

        tpl.with_user(self.doc_user_a).unlink()
        self.assertFalse(tpl.exists())

    def test_a5_xlsx_and_csv_conversion_and_limits(self) -> None:
        partner_link = self.env["res.partner"].create({"name": "Meridian Client"})
        xlsx_att = self.env["ir.attachment"].create(
            {
                "name": "regional_numbers.xlsx",
                "raw": _build_xlsx_archive(
                    sheet_count=2, include_image=True, extra_file="evil/payload.exe"
                ),
                "mimetype": _XLSX_MIME,
            }
        )
        xlsx_doc = self.env[_DOC_MODEL].create(
            {
                "name": "regional_numbers.xlsx",
                "type": "binary",
                "folder_id": self.work_folder.id,
                "attachment_id": xlsx_att.id,
                "res_model": "res.partner",
                "res_id": partner_link.id,
            }
        )
        self.assertTrue(xlsx_doc._get_is_multipage())
        self.env[_ACCESS_MODEL].create(
            {
                "document_id": xlsx_doc.id,
                "partner_id": self.portal_user.partner_id.id,
                "role": "edit",
            }
        )
        imp_wiz = self.env[_IMPORT_WIZ].create(
            {"document_id": xlsx_doc.id, "archive_document": True}
        )
        self.assertFalse(imp_wiz.is_csv)
        open_act = imp_wiz.import_to_spreadsheet()
        converted = self.env[_DOC_MODEL].browse(open_act["params"]["spreadsheet_id"])
        self.assertEqual(converted.name, "regional_numbers")
        self.assertEqual(converted.handler, "spreadsheet")
        self.assertTrue(converted.is_multipage)
        self.assertEqual(converted.res_model, "res.partner")
        self.assertEqual(converted.res_id, partner_link.id)
        self.assertEqual(len(converted.spreadsheet_image_ids), 1)
        self.assertNotIn("evil/payload.exe", json.loads(converted.spreadsheet_data))
        self.assertFalse(xlsx_doc.active)
        portal_grant = converted.access_ids.filtered(
            lambda g: g.partner_id == self.portal_user.partner_id
        )
        self.assertEqual(portal_grant.role, "view")

        # Semicolon CSV import
        csv_att = self.env["ir.attachment"].create(
            {
                "name": "metrics.csv",
                "raw": b"Item;Qty;Price\nDesk;4;350\nChair;8;120\n",
                "mimetype": "text/csv",
            }
        )
        csv_doc = self.env[_DOC_MODEL].create(
            {
                "name": "metrics.csv",
                "type": "binary",
                "folder_id": self.work_folder.id,
                "attachment_id": csv_att.id,
            }
        )
        csv_wiz = self.env[_IMPORT_WIZ].create(
            {
                "document_id": csv_doc.id,
                "csv_separator_type": "semicolon",
                "archive_document": False,
            }
        )
        self.assertTrue(csv_wiz.is_csv)
        self.assertEqual(csv_wiz.csv_separator, ";")
        csv_act = csv_wiz.import_to_spreadsheet()
        csv_sheet = self.env[_DOC_MODEL].browse(csv_act["params"]["spreadsheet_id"])
        cells = json.loads(csv_sheet.spreadsheet_data)["sheets"][0]["cells"]
        self.assertEqual(cells.get("A1"), "Item")
        self.assertEqual(cells.get("B2"), "4")
        self.assertEqual(cells.get("C3"), "120")

        # Non-XLSX, corrupted zip, and >1000 entries rejections
        bad_att = self.env["ir.attachment"].create(
            {"name": "notes.txt", "raw": b"plain text", "mimetype": "text/plain"}
        )
        bad_doc = self.env[_DOC_MODEL].create(
            {"name": "notes.txt", "type": "binary", "attachment_id": bad_att.id}
        )
        with self.assertRaises(UserError):
            bad_doc._clone_xlsx_into_spreadsheet()

        corrupt_buf = io.BytesIO()
        with zipfile.ZipFile(corrupt_buf, "w") as zf:
            zf.writestr("readme.txt", "missing content types")
        corrupt_att = self.env["ir.attachment"].create(
            {"name": "broken.xlsx", "raw": corrupt_buf.getvalue(), "mimetype": _XLSX_MIME}
        )
        corrupt_doc = self.env[_DOC_MODEL].create(
            {"name": "broken.xlsx", "type": "binary", "attachment_id": corrupt_att.id}
        )
        with self.assertRaises(UserError):
            corrupt_doc._clone_xlsx_into_spreadsheet()

        many_buf = io.BytesIO()
        with zipfile.ZipFile(many_buf, "w", zipfile.ZIP_STORED) as zf:
            zf.writestr("[Content_Types].xml", "<Types/>")
            for idx in range(1002):
                zf.writestr(f"xl/worksheets/s{idx}.xml", "<w/>")
        many_att = self.env["ir.attachment"].create(
            {"name": "huge.xlsx", "raw": many_buf.getvalue(), "mimetype": _XLSX_MIME}
        )
        many_doc = self.env[_DOC_MODEL].create(
            {"name": "huge.xlsx", "type": "binary", "attachment_id": many_att.id}
        )
        with self.assertRaises(UserError):
            many_doc._clone_xlsx_into_spreadsheet()

    def test_a6_osheet_upload_and_chatter_xlsx_export(self) -> None:
        self.doc_user_a.sudo().password = "pw_e2b_upload"
        self.authenticate(self.doc_user_a.login, "pw_e2b_upload")
        payload = json.dumps(_sample_workbook("Uploaded")).encode("utf-8")
        resp = self.url_open(
            "/documents/upload/",
            data={"folder_id": str(self.work_folder.id)},
            files={"ufile": ("forecast_2026.osheet.json", payload, "application/json")},
        )
        self.assertEqual(resp.status_code, 200)
        ids = resp.json().get("ids", [])
        self.assertEqual(len(ids), 1)
        uploaded = self.env[_DOC_MODEL].browse(ids[0])
        self.assertEqual(uploaded.handler, "spreadsheet")
        self.assertEqual(uploaded.mimetype, _OSHEET_MIME)
        self.assertEqual(uploaded.name, "forecast_2026")

        bad_resp = self.url_open(
            "/documents/upload/",
            data={"folder_id": str(self.work_folder.id)},
            files={"ufile": ("broken.osheet (1).json", b"{not valid json", "application/json")},
        )
        self.assertEqual(bad_resp.status_code, 400)

        # Chatter conversion exports .xlsx and cleans temporary unlinked o-spreadsheet attachment
        temp_att = self.env["ir.attachment"].create(
            {"name": "temp.osheet.json", "raw": b"{}", "mimetype": _OSHEET_MIME}
        )
        partner = self.env["res.partner"].create({"name": "Chatter Recipient"})
        exported = self.env[_DOC_MODEL].create_xlsx_attachment_from_spreadsheet(
            [
                {
                    "name": "Board Pack",
                    "files": [{"path": "[Content_Types].xml", "content": "<Types/>"}],
                }
            ],
            res_model="res.partner",
            res_id=partner.id,
            unlink_attachment_ids=[temp_att.id],
        )
        self.assertEqual(len(exported), 1)
        self.assertEqual(exported[0]["name"], "Board Pack.xlsx")
        self.assertEqual(exported[0]["mimetype"], _XLSX_MIME)
        self.assertFalse(temp_att.exists())

    def test_a7_freeze_and_share_immutability(self) -> None:
        src = (
            self.env[_DOC_MODEL]
            .with_user(self.doc_user_a)
            .create(
                {
                    "name": "Margin Model",
                    "handler": "spreadsheet",
                    "folder_id": self.work_folder.id,
                    "access_internal": "edit",
                    "access_via_link": "none",
                    "spreadsheet_data": json.dumps(_sample_workbook("Margin")),
                }
            )
        )
        self.env[_ACCESS_MODEL].create(
            {
                "document_id": src.id,
                "partner_id": self.doc_user_b.partner_id.id,
                "role": "edit",
            }
        )
        frozen_res = src.action_freeze_and_copy(
            json.dumps(_sample_workbook("Frozen")),
            [{"path": "[Content_Types].xml", "content": "<Types/>"}],
        )
        frozen = self.env[_DOC_MODEL].sudo().browse(frozen_res["id"])
        self.assertEqual(frozen.handler, "frozen_spreadsheet")
        self.assertEqual(frozen.folder_id.handler, "frozen_folder")
        self.assertEqual(frozen.folder_id.access_internal, "none")
        self.assertEqual(frozen.folder_id.access_via_link, "none")
        self.assertFalse(frozen.folder_id.owner_id)
        self.assertTrue(frozen.name.startswith("Frozen at "))
        self.assertEqual(frozen.access_internal, "view")
        self.assertEqual(frozen.access_via_link, "view")
        self.assertTrue(frozen.is_access_via_link_hidden)
        self.assertTrue(frozen.excel_export)
        copied_grant = frozen.access_ids.filtered(
            lambda g: g.partner_id == self.doc_user_b.partner_id
        )
        self.assertEqual(copied_grant.role, "view")

        # Explicit edit grant blocked by ORM constraint
        with self.assertRaises(ValidationError):
            self.env[_ACCESS_MODEL].create(
                {
                    "document_id": frozen.id,
                    "partner_id": self.doc_user_a.partner_id.id,
                    "role": "edit",
                }
            )
        # SQL check constraint blocks direct edit assignment on access_internal / access_via_link
        with self.assertRaises(psycopg2.IntegrityError), mute_logger("odoo.sql_db"):
            with self.env.cr.savepoint():
                frozen.write({"access_internal": "edit"})
        with self.assertRaises(psycopg2.IntegrityError), mute_logger("odoo.sql_db"):
            with self.env.cr.savepoint():
                frozen.write({"access_via_link": "edit"})

        # Collaborative dispatch returns False and parent folder cascade ignores frozen subtree
        self.assertFalse(frozen._dispatch_spreadsheet_message({"type": "REMOTE_REVISION"}))
        self.work_folder.action_update_access_rights(access_internal="edit", access_via_link="none")
        frozen.invalidate_recordset(["access_internal", "access_via_link"])
        self.assertEqual(frozen.access_internal, "view")
        self.assertEqual(frozen.folder_id.access_internal, "none")

        # Content route serves .xlsx bytes on frozen snapshot and rejects live spreadsheet
        dl_frozen = self.url_open(f"/documents/content/{frozen.access_token}?download=1")
        self.assertEqual(dl_frozen.status_code, 200)
        self.assertIn("spreadsheetml.sheet", dl_frozen.headers.get("Content-Type", ""))
        src.sudo().write({"access_via_link": "view"})
        dl_live = self.url_open(f"/documents/content/{src.access_token}?download=1")
        self.assertEqual(dl_live.status_code, 403)

    def test_a8_portal_owner_external_share_and_token_routing(self) -> None:
        with self.assertRaises(AccessError):
            self.env[_DOC_MODEL].create(
                {
                    "name": "Invalid Portal Sheet",
                    "handler": "spreadsheet",
                    "owner_id": self.portal_user.id,
                }
            )
        sheet = self.env[_DOC_MODEL].create(
            {
                "name": "External Shared Plan",
                "handler": "spreadsheet",
                "folder_id": self.work_folder.id,
                "access_internal": "edit",
                "access_via_link": "none",
            }
        )
        self.assertFalse(sheet.is_shared_externally)
        self.assertGreaterEqual(len(sheet.access_token), 24)
        grant = self.env[_ACCESS_MODEL].create(
            {
                "document_id": sheet.id,
                "partner_id": self.portal_user.partner_id.id,
                "role": "view",
            }
        )
        sheet.invalidate_recordset(["is_shared_externally"])
        self.assertTrue(sheet.is_shared_externally)
        grant.unlink()
        sheet.write({"access_via_link": "view"})
        sheet.invalidate_recordset(["is_shared_externally"])
        self.assertTrue(sheet.is_shared_externally)

        # Public redirect -> /documents/<token>
        pub_resp = self.url_open(f"/odoo/spreadsheet/{sheet.access_token}", allow_redirects=False)
        self.assertEqual(pub_resp.status_code, 307)
        self.assertIn(f"/documents/{sheet.access_token}", pub_resp.headers.get("Location", ""))

        # Internal redirect -> /odoo/spreadsheet/<id>?access_token=<token>
        self.doc_user_a.sudo().password = "pw_e2b_a"
        self.authenticate(self.doc_user_a.login, "pw_e2b_a")
        int_resp = self.url_open(f"/odoo/spreadsheet/{sheet.access_token}", allow_redirects=False)
        self.assertEqual(int_resp.status_code, 307)
        loc = int_resp.headers.get("Location", "")
        self.assertIn(f"/odoo/spreadsheet/{sheet.id}", loc)
        self.assertIn(f"access_token={sheet.access_token}", loc)

        # Non-spreadsheet document raises ValidationError on metadata request
        plain = self.env[_DOC_MODEL].create({"name": "Plain", "type": "binary", "raw": b"abc"})
        with self.assertRaises(ValidationError):
            plain._get_spreadsheet_metadata()

    def test_a12_multicompany_and_readonly_folder_freeze(self) -> None:
        sheet_ro = (
            self.env[_DOC_MODEL]
            .sudo()
            .create(
                {
                    "name": "Locked Folder Sheet",
                    "handler": "spreadsheet",
                    "folder_id": self.readonly_folder.id,
                    "access_internal": "view",
                    "owner_id": False,
                }
            )
        )
        with self.assertRaises(AccessError):
            sheet_ro.with_user(self.doc_user_a).action_freeze_and_copy("{}", [])

        company_b = self.env["res.company"].create({"name": "Northwind Subsidiary E2b"})
        folder_b = self.env[_DOC_MODEL].create(
            {
                "name": "Subsidiary Folder",
                "type": "folder",
                "company_id": company_b.id,
                "access_internal": "edit",
                "owner_id": False,
            }
        )
        doc_b = self.env[_DOC_MODEL].create(
            {
                "name": "Subsidiary Budget",
                "handler": "spreadsheet",
                "folder_id": folder_b.id,
            }
        )
        self.assertEqual(doc_b.company_id, company_b)
        if "account.working.file.sheet" in self.env:
            acct_sel = self.env["account.working.file.sheet"]._get_spreadsheet_selector()
            doc_sel = self.env[_DOC_MODEL].with_user(self.doc_user_a)._get_spreadsheet_selector()
            self.assertLess(doc_sel["sequence"], acct_sel["sequence"])

    def test_workspace_spreadsheets_only_coinstall_fetch(self) -> None:
        sheet = self.env[_DOC_MODEL].create(
            {
                "name": "Coinstall Workspace Grid",
                "type": "binary",
                "handler": "spreadsheet",
                "folder_id": self.work_folder.id,
                "access_internal": "edit",
                "owner_id": False,
            }
        )
        plain = self.env[_DOC_MODEL].create(
            {
                "name": "Coinstall Plain Memo.txt",
                "type": "binary",
                "raw": b"plain-memo",
                "folder_id": self.work_folder.id,
                "access_internal": "edit",
                "owner_id": False,
            }
        )
        rpc_payload = (
            self.env[_DOC_MODEL]
            .with_user(self.doc_user_a)
            .get_workspace_data(folder_key=self.work_folder.id, spreadsheets_only=True)
        )
        returned_ids = {row["id"] for row in rpc_payload.get("files", [])}
        self.assertIn(sheet.id, returned_ids)
        self.assertNotIn(plain.id, returned_ids)
        self.assertTrue(rpc_payload.get("spreadsheet_enabled"))

    def test_browser_token_route_mounts_editor_preserving_url(self) -> None:
        sheet = self.env[_DOC_MODEL].create(
            {
                "name": "Direct Token Route Grid",
                "type": "binary",
                "handler": "spreadsheet",
                "folder_id": self.work_folder.id,
                "access_internal": "edit",
                "access_via_link": "view",
                "owner_id": False,
                "spreadsheet_data": json.dumps(_sample_workbook("Route")),
            }
        )
        token = sheet.sudo().access_token
        script = f"""
        (async () => {{
            const expectedToken = {json.dumps(token)};
            const deadline = Date.now() + 25000;
            while (Date.now() < deadline) {{
                const canvas = document.querySelector(".o-spreadsheet .o-grid canvas");
                if (canvas && window.location.pathname.includes(expectedToken)) {{
                    console.log("test successful");
                    return;
                }}
                await new Promise((r) => setTimeout(r, 200));
            }}
            console.error("TOKEN_ROUTE_TIMEOUT:", window.location.href);
        }})();
        """
        self.browser_js(
            f"/odoo/spreadsheet/{token}",
            script,
            login="admin",
            ready="document.readyState === 'complete'",
        )

    def test_r14_root_relationship_file_extracted(self) -> None:
        buf = io.BytesIO(_build_xlsx_archive(sheet_count=1, include_image=False))
        with zipfile.ZipFile(buf, "a", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(
                "_rels/.rels",
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                'relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
            )
        att = self.env["ir.attachment"].create(
            {"name": "root_rels.xlsx", "raw": buf.getvalue(), "mimetype": _XLSX_MIME}
        )
        doc = self.env[_DOC_MODEL].create(
            {
                "name": "root_rels.xlsx",
                "type": "binary",
                "folder_id": self.work_folder.id,
                "attachment_id": att.id,
            }
        )
        unzipped, _images = doc._unzip_xlsx()
        self.assertIn("_rels/.rels", unzipped)
        self.assertIn("xl/workbook.xml", unzipped)
        self.assertIn("xl/_rels/workbook.xml.rels", unzipped)
        self.assertIsInstance(unzipped["_rels/.rels"], str)
        # Non-whitelisted files stay ignored.
        buf2 = io.BytesIO(
            _build_xlsx_archive(sheet_count=1, include_image=False, extra_file="xl/notes.exe")
        )
        att2 = self.env["ir.attachment"].create(
            {"name": "root_rels2.xlsx", "raw": buf2.getvalue(), "mimetype": _XLSX_MIME}
        )
        doc2 = self.env[_DOC_MODEL].create(
            {
                "name": "root_rels2.xlsx",
                "type": "binary",
                "folder_id": self.work_folder.id,
                "attachment_id": att2.id,
            }
        )
        unzipped2, _images2 = doc2._unzip_xlsx()
        self.assertNotIn("xl/notes.exe", unzipped2)

    def test_r15_save_template_stores_display_thumbnail_and_clean_context(self) -> None:
        thumb_b64 = base64.b64encode(_TINY_PNG).decode("ascii")
        wiz = (
            self.env[_SAVE_WIZ]
            .with_user(self.doc_user_a)
            .with_context(
                default_template_name="R15 Template",
                default_thumbnail=thumb_b64,
                default_display_thumbnail=thumb_b64,
                default_spreadsheet_data=json.dumps(_sample_workbook("R15")),
                active_model="ir.actions.actions",
                active_id=1,
                search_default_mine=1,
                bin_size=True,
                default_sequence=999,
            )
            .create({})
        )
        wiz.save_template()
        tpl = (
            self.env[_TPL_MODEL]
            .sudo()
            .search([("name", "=", "R15 Template")], order="id desc", limit=1)
        )
        self.assertTrue(tpl)
        # The shared thumbnail field stays empty; the creator's per-user display
        # thumbnail carries the supplied image.
        self.assertFalse(tpl.thumbnail)
        self.assertTrue(tpl.display_thumbnail)
        thumb_att = self.env["ir.attachment"].sudo().search(
            [
                ("res_field", "=", "display_thumbnail"),
                ("res_model", "=", _TPL_MODEL),
                ("res_id", "=", tpl.id),
                ("create_uid", "=", self.doc_user_a.id),
            ]
        )
        self.assertTrue(thumb_att)
        # The template is created with a cleaned context: a context default on an
        # unrelated field does not leak into the created template record.
        self.assertEqual(tpl.sequence, 100)
        # The template data (name and comment stripping) is unchanged.
        self.assertEqual(tpl.name, "R15 Template")
        self.assertNotIn("comments", json.loads(tpl.spreadsheet_data)["sheets"][0])
