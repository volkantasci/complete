# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import io
import json

from odoo import Command
from odoo.tests.common import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestMrpPlmUiAndReports(HttpCase):
    """Verify PLM views compile cleanly, HTML/PDF reports render, and upload controller works."""

    def test_all_plm_views_compile_without_error(self):
        views_to_check = [
            ("mrp.eco", "mrp_plm.mrp_eco_search_view"),
            ("mrp.eco", "mrp_plm.mrp_eco_kanban_view"),
            ("mrp.eco", "mrp_plm.mrp_eco_list_view"),
            ("mrp.eco", "mrp_plm.mrp_eco_calendar_view"),
            ("mrp.eco", "mrp_plm.mrp_eco_pivot_view"),
            ("mrp.eco", "mrp_plm.mrp_eco_graph_view"),
            ("mrp.eco", "mrp_plm.mrp_eco_activity_view"),
            ("mrp.eco", "mrp_plm.mrp_eco_form_view"),
            ("mrp.eco.type", "mrp_plm.mrp_eco_type_kanban_view"),
            ("mrp.eco.type", "mrp_plm.mrp_eco_type_list_view"),
            ("mrp.eco.type", "mrp_plm.mrp_eco_type_form_view"),
            ("mrp.eco.stage", "mrp_plm.mrp_eco_stage_list_view"),
            ("mrp.eco.stage", "mrp_plm.mrp_eco_stage_kanban_view"),
            ("mrp.eco.stage", "mrp_plm.mrp_eco_stage_form_view"),
            ("mrp.eco.tag", "mrp_plm.mrp_eco_tag_list_view"),
            ("mrp.eco.tag", "mrp_plm.mrp_eco_tag_form_view"),
            ("mrp.eco.update.product.version", "mrp_plm.mrp_eco_update_product_version_form"),
            ("product.document", "mrp_plm.product_document_kanban_plm"),
            ("product.document", "mrp_plm.product_document_kanban_plm_readonly"),
            ("product.template", "mrp_plm.product_template_tree_view_used_in"),
            ("mrp.bom", "mrp.mrp_bom_form_view"),
            ("mrp.bom", "mrp.mrp_bom_tree_view"),
            ("mrp.bom.line", "mrp.mrp_bom_line_view_list"),
            ("mrp.production", "mrp.mrp_production_form_view"),
            ("product.template", "product.product_template_form_view"),
        ]
        for model_name, xmlid in views_to_check:
            view = self.env.ref(xmlid)
            compiled = self.env[model_name].get_view(view_id=view.id, view_type=view.type)
            self.assertIn("arch", compiled, f"Failed to compile {xmlid}")

        # Verify Used In product list renders exactly ONE Version column
        used_in_view = self.env.ref("mrp_plm.product_template_tree_view_used_in")
        used_in_arch = self.env["product.template"].get_view(
            view_id=used_in_view.id, view_type="list"
        )["arch"]
        self.assertEqual(used_in_arch.count('name="version"'), 1)

    def test_eco_changes_report_and_bom_overview_payload(self):
        comp = self.env["product.product"].create(
            {"name": "Report Bolt", "is_storable": True, "standard_price": 5.0}
        )
        tmpl = self.env["product.template"].create(
            {"name": "Report Assembly", "is_storable": True}
        )
        bom = self.env["mrp.bom"].create(
            {
                "product_tmpl_id": tmpl.id,
                "bom_line_ids": [Command.create({"product_id": comp.id, "product_qty": 2.0})],
            }
        )
        eco = self.env["mrp.eco"].create(
            {
                "name": "Report Smoke ECO",
                "product_tmpl_id": tmpl.id,
                "bom_id": bom.id,
            }
        )
        eco.action_new_revision()
        eco.new_bom_id.bom_line_ids[0].product_qty = 5.0

        html_bytes, content_type = self.env["ir.actions.report"]._render_qweb_html(
            "mrp_plm.eco_changes", [eco.id]
        )
        self.assertEqual(content_type, "html")
        rendered = html_bytes.decode("utf-8")
        self.assertIn("ECO Changes Summary", rendered)
        self.assertIn("Report Bolt", rendered)
        self.assertIn("+3", rendered)

        overview = self.env["report.mrp.report_bom_structure"].get_html(bom_id=bom.id)
        self.assertTrue(overview.get("has_ecos"))
        self.assertEqual(overview["lines"].get("version"), 1)
        self.assertEqual(overview["lines"].get("ecos"), 1)

    def test_product_document_upload_controller_accepts_mrp_eco(self):
        eco = self.env["mrp.eco"].create({"name": "Upload Controller Test"})
        self.authenticate("admin", "admin")
        csrf_token = self.env["ir.http"]._session_token() if hasattr(
            self.env["ir.http"], "_session_token"
        ) else None
        payload = {
            "res_model": "mrp.eco",
            "res_id": str(eco.id),
        }
        if csrf_token:
            payload["csrf_token"] = csrf_token
        else:
            import re  # noqa: PLC0415

            response_home = self.url_open("/odoo/plm")
            self.assertEqual(response_home.status_code, 200)
            match = re.search(r'csrf_token["\']?\s*[:=]\s*["\']([^"\']+)["\']', response_home.text)
            if match:
                payload["csrf_token"] = match.group(1)

        resp = self.url_open(
            "/product/document/upload",
            data=payload,
            files={"ufile": ("spec_upload.txt", io.BytesIO(b"hello plm"), "text/plain")},
        )
        self.assertEqual(resp.status_code, 200)
        parsed = json.loads(resp.text)
        self.assertIn("success", parsed)
        uploaded = self.env["product.document"].search(
            [
                ("res_model", "=", "mrp.eco"),
                ("res_id", "=", eco.id),
                ("name", "=", "spec_upload.txt"),
            ]
        )
        self.assertEqual(len(uploaded), 1)

    def _make_bom_with_overview_product(self, name):
        comp = self.env["product.product"].create(
            {"name": name + " Bolt", "is_storable": True, "standard_price": 5.0}
        )
        tmpl = self.env["product.template"].create({"name": name, "is_storable": True})
        bom = self.env["mrp.bom"].create(
            {
                "product_tmpl_id": tmpl.id,
                "bom_line_ids": [Command.create({"product_id": comp.id, "product_qty": 2.0})],
            }
        )
        return tmpl, bom

    def test_a11_bom_overview_eco_columns_and_boolean_flag(self):
        """A11: BoM Overview ECO columns follow the boolean of the active-ECO flag."""
        Report = self.env["report.mrp.report_bom_structure"]
        tmpl_with, bom_with = self._make_bom_with_overview_product("A11 With ECO")
        _tmpl_without, bom_without = self._make_bom_with_overview_product("A11 No ECO")

        # Without any active ECO: the flag is a real boolean False.
        before = Report.get_html(bom_id=bom_without.id)
        self.assertIs(before.get("has_ecos"), False)
        self.assertFalse(before["lines"].get("ecos"))

        eco = self.env["mrp.eco"].create(
            {
                "name": "A11 Overview ECO",
                "product_tmpl_id": tmpl_with.id,
                "bom_id": bom_with.id,
            }
        )
        eco.action_new_revision()

        with_eco = Report.get_html(bom_id=bom_with.id)
        self.assertIs(with_eco.get("has_ecos"), True)
        self.assertGreaterEqual(with_eco["lines"].get("ecos"), 1)
        self.assertEqual(with_eco["lines"].get("version"), 1)

        # PDF version keeps the same ECO columns whenever the hierarchy has active ECOs.
        pdf_report = self.env["ir.actions.report"]._render_qweb_html(
            "mrp.report_bom_structure", [bom_with.id]
        )
        self.assertIn("BoM Version", pdf_report[0].decode("utf-8"))

        # Browser check: columns appear only when the flag is true.
        self.browser_js(
            f"/odoo/boms/{bom_with.id}",
            """
            (async () => {
                const waitFor = async (pred, ms = 30000) => {
                    const end = Date.now() + ms;
                    while (Date.now() < end) {
                        try { if (pred()) return; } catch (e) {}
                        await new Promise((r) => setTimeout(r, 100));
                    }
                    throw new Error('timeout waiting for overview');
                };
                await waitFor(() => document.querySelector('.o_form_view'));
                await waitFor(() =>
                    [...document.querySelectorAll('button')].some(
                        (b) => (b.textContent || '').includes('BoM Overview')
                    )
                );
                const overviewBtn = [...document.querySelectorAll('button')].find(
                    (b) => (b.textContent || '').includes('BoM Overview')
                );
                if (!overviewBtn) throw new Error('BoM Overview button missing');
                overviewBtn.click();
                await waitFor(() =>
                    document.querySelector('.o_mrp_overview table, .o_mrp_overview th')
                );
                await waitFor(() =>
                    [...document.querySelectorAll('.o_mrp_overview th')].some((th) =>
                        (th.textContent || '').includes('ECOs')
                    )
                );
                console.log('test successful');
            })().catch((e) => { console.error(e); throw e; });
            """,
            login="admin",
            timeout=120,
        )
