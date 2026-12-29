# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
# ruff: noqa: E501
import base64
import io

from odoo.addons.sign.models.sign_pdf_utils import generate_sample_contract_pdf
from odoo.tests import HttpCase, tagged


def generate_arabic_cmap_pdf():
    """1-page PDF with Arabic (embedded Unicode font) and a CID/CMap font."""
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas as rl_canvas

    pdfmetrics.registerFont(
        TTFont("DejaVuSans", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    )
    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    buf = io.BytesIO()
    canv = rl_canvas.Canvas(buf, pagesize=letter)
    w, h = letter
    canv.setFont("DejaVuSans", 18)
    canv.drawString(64, h - 72, "عقد خدمات Agreement")
    canv.setFont("DejaVuSans", 11)
    canv.drawString(64, h - 110, "Arabic text with an embedded Unicode font.")
    canv.setFont("STSong-Light", 16)
    canv.drawString(64, h - 160, "合同服务协议")
    canv.setFont("Helvetica", 11)
    canv.drawString(64, h - 200, "English standard font text.")
    canv.showPage()
    canv.save()
    return buf.getvalue()


def generate_helvetica_invoice_pdf():
    """1-page English invoice using non-embedded standard Helvetica fonts."""
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas as rl_canvas

    buf = io.BytesIO()
    canv = rl_canvas.Canvas(buf, pagesize=letter)
    w, h = letter
    canv.setFont("Helvetica-Bold", 22)
    canv.drawString(64, h - 90, "INVOICE")
    canv.setFont("Helvetica", 14)
    canv.drawString(64, h - 130, "Lumber Supply Co.")
    canv.setFont("Helvetica", 11)
    canv.drawString(64, h - 160, "Invoice Number: INV-2026-0042")
    canv.showPage()
    canv.save()
    return buf.getvalue()


WAIT_HELPER_JS = """
const waitFor = (fn, label, ms = 18000) =>
    new Promise((resolve, reject) => {
        const start = Date.now();
        const tick = () => {
            const res = fn();
            if (res) return resolve(res);
            if (Date.now() - start > ms) {
                return reject(new Error("Timeout waiting for " + label));
            }
            setTimeout(tick, 120);
        };
        tick();
    });
const waitForPaintedPdfCanvas = (label) =>
    waitFor(() => {
        const canvas = document.querySelector("canvas.o_sign_pdf_page_canvas");
        if (!canvas || canvas.width <= 300 || canvas.height <= 200) {
            return null;
        }
        const ctx = canvas.getContext("2d");
        if (!ctx) return null;
        const data = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
        let nonWhite = 0;
        for (let i = 0; i < data.length; i += 64) {
            if (data[i] < 245 || data[i + 1] < 245 || data[i + 2] < 245) {
                nonWhite++;
                if (nonWhite > 20) return canvas;
            }
        }
        return null;
    }, label, 20000);
"""


@tagged("post_install", "-at_install")
class TestSignUI(HttpCase):
    """Headless Chrome end-to-end UI tests for Sign (Scenarios A1-A8)."""

    def _seed_ui_fixtures(self):
        pdf_b64 = base64.b64encode(generate_sample_contract_pdf("Complete NDA Agreement")).decode(
            "ascii"
        )
        role_cust = self.env.ref("sign.sign_item_role_default")
        role_comp = self.env.ref("sign.sign_item_role_company")
        role_del = self.env["sign.item.role"].create(
            {"name": "Partner Signer", "change_authorized": True}
        )
        tag_nda = self.env.ref("sign.sign_template_tag_nda")
        t_name = self.env.ref("sign.sign_item_type_name")
        t_sig = self.env.ref("sign.sign_item_type_signature")

        admin_user = self.env.ref("base.user_admin")
        # 1. Editable 2-role template (zero requests -> open for editor & Send modal)
        res_edit = (
            self.env["sign.template"]
            .with_user(admin_user)
            .create_from_attachment_data(
                [{"name": "Editable MSA.pdf", "datas": pdf_b64}],
                active=True,
                name="Editable MSA",
            )
        )
        tpl_edit = self.env["sign.template"].browse(res_edit["id"])
        tpl_edit.write({"tag_ids": [(4, tag_nda.id)]})
        doc_edit = tpl_edit.document_ids[0]
        self.env["sign.item"].create(
            [
                {
                    "document_id": doc_edit.id,
                    "type_id": t_name.id,
                    "responsible_id": role_cust.id,
                    "page": 1,
                    "posX": 0.12,
                    "posY": 0.25,
                    "width": 0.28,
                    "height": 0.03,
                    "name": "Customer Name",
                },
                {
                    "document_id": doc_edit.id,
                    "type_id": t_sig.id,
                    "responsible_id": role_comp.id,
                    "page": 1,
                    "posX": 0.12,
                    "posY": 0.45,
                    "width": 0.28,
                    "height": 0.065,
                    "name": "Company Signature",
                },
            ]
        )

        # 2. Single-role template with active request + shared link for public signing & portal
        res_single = (
            self.env["sign.template"]
            .with_user(admin_user)
            .create_from_attachment_data(
                [{"name": "Client NDA.pdf", "datas": pdf_b64}],
                active=True,
                name="Client NDA",
            )
        )
        tpl_single = self.env["sign.template"].browse(res_single["id"])
        tpl_single.write({"tag_ids": [(4, tag_nda.id)]})
        doc_single = tpl_single.document_ids[0]
        self.env["sign.item"].create(
            [
                {
                    "document_id": doc_single.id,
                    "type_id": t_name.id,
                    "responsible_id": role_del.id,
                    "page": 1,
                    "posX": 0.12,
                    "posY": 0.30,
                    "width": 0.28,
                    "height": 0.03,
                    "name": "Full Name",
                },
                {
                    "document_id": doc_single.id,
                    "type_id": t_sig.id,
                    "responsible_id": role_del.id,
                    "page": 1,
                    "posX": 0.12,
                    "posY": 0.48,
                    "width": 0.30,
                    "height": 0.07,
                    "name": "Signature",
                },
            ]
        )

        portal_user = self.env["res.users"].create(
            {
                "name": "Portal Signer",
                "login": "portal_sign_ui_test",
                "password": "portal_sign_ui_test",
                "email": "portal.signer@example.test",
                "group_ids": [(6, 0, [self.env.ref("base.group_portal").id])],
            }
        )
        ext_partner = self.env["res.partner"].create(
            {"name": "Jane Public", "email": "jane.public@example.test"}
        )

        req_public = self.env["sign.request"].create(
            {
                "template_id": tpl_single.id,
                "reference": "Client NDA - Jane Public",
                "request_item_ids": [
                    (0, 0, {"role_id": role_del.id, "partner_id": ext_partner.id})
                ],
            }
        )
        req_portal = self.env["sign.request"].create(
            {
                "template_id": tpl_single.id,
                "reference": "Client NDA - Portal User",
                "request_item_ids": [
                    (0, 0, {"role_id": role_del.id, "partner_id": portal_user.partner_id.id})
                ],
            }
        )
        tpl_single.open_shared_sign_request()
        req_shared = self.env["sign.request"].search(
            [("template_id", "=", tpl_single.id), ("state", "=", "shared")], limit=1
        )
        return {
            "tpl_edit": tpl_edit,
            "tpl_single": tpl_single,
            "req_public": req_public,
            "req_portal": req_portal,
            "req_shared": req_shared,
            "portal_user": portal_user,
        }

    def test_chrome_backend_dashboards_editor_wizards_and_config(self):
        fx = self._seed_ui_fixtures()
        act_all = self.env.ref("sign.sign_request_action_all_documents")
        act_tpl = self.env.ref("sign.sign_template_action")
        act_fields = self.env.ref("sign.sign_item_type_action")

        # Part 1: All Documents List -> Kanban -> Preview -> Details form (A1, A5)
        js_docs = f"""
        (async () => {{
            {WAIT_HELPER_JS}
            await waitFor(
                () => document.querySelector(".o_sign_upload_pdf_btn"),
                "Upload PDF button"
            );
            await waitFor(
                () => document.querySelector(".o_sign_signer_pill"),
                "Signer pills"
            );

            const kanbanBtn = await waitFor(
                () => document.querySelector(".o_cp_switch_buttons button.o_kanban"),
                "Kanban switch"
            );
            kanbanBtn.click();
            await waitFor(
                () => document.querySelector(".o_sign_request_card_body"),
                "Documents Kanban card"
            );
            await waitFor(
                () => document.querySelector(".o_sign_kanban_signers"),
                "Kanban signer checklist"
            );
            const ghost = document.querySelector(".o_sign_request_kanban .o_kanban_ghost");
            if (ghost) {{
                const gStyle = getComputedStyle(ghost);
                if (gStyle.borderTopWidth !== "0px" && gStyle.borderTopStyle !== "none") {{
                    throw new Error("Kanban ghost card must not draw borders");
                }}
            }}

            const reqLinks = Array.from(
                document.querySelectorAll(".o_sign_request_card_body a")
            );
            const targetLink =
                reqLinks.find((a) => a.textContent.includes("Jane Public")) || reqLinks[0];
            targetLink.click();
            await waitFor(
                () => document.querySelector(".o_sign_doc_viewer_shell"),
                "Backend Document Preview"
            );
            await waitForPaintedPdfCanvas("Painted Document Preview PDF.js canvas");

            const cogBtn = await waitFor(
                () => document.querySelector(".o_sign_doc_viewer_shell .o_sign_cog_btn"),
                "Preview cog menu"
            );
            cogBtn.click();
            const detailsItem = await waitFor(
                () =>
                    Array.from(document.querySelectorAll(".o-dropdown-item")).find(
                        (el) => el.textContent.trim() === "Details"
                    ),
                "Details menu item"
            );
            detailsItem.click();
            await waitFor(
                () => document.querySelector(".o_form_view .o_form_sheet"),
                "Request Details form"
            );
            const formText = document.querySelector(".o_form_view").textContent;
            if (!formText.includes("Signers") || !formText.includes("Activity Logs")) {{
                throw new Error("Request Details missing Signers or Activity Logs tab");
            }}
            console.log("test successful");
        }})().catch((err) => {{
            console.error(err);
            throw err;
        }});
        """
        self.browser_js(f"/odoo/action-{act_all.id}", js_docs, login="admin", timeout=90)

        # Part 2: Templates Library, SearchPanel, Send & Share modals, Template Editor (A2-A4)
        js_tpl = f"""
        (async () => {{
            {WAIT_HELPER_JS}
            await waitFor(() => document.querySelector(".o_sign_tpl_row"), "Templates rows");
            await waitFor(() => document.querySelector(".o_search_panel"), "SearchPanel");

            const rows = Array.from(document.querySelectorAll(".o_sign_tpl_row"));
            const msaRow = rows.find((r) => r.textContent.includes("Editable MSA"));
            const ndaRow = rows.find((r) => r.textContent.includes("Client NDA"));
            if (!msaRow || !ndaRow) {{
                throw new Error("Expected Editable MSA and Client NDA rows");
            }}
            const msaBtns = Array.from(msaRow.querySelectorAll("button")).map((b) =>
                b.textContent.trim()
            );
            const ndaBtns = Array.from(ndaRow.querySelectorAll("button")).map((b) =>
                b.textContent.trim()
            );
            if (msaBtns.includes("Share")) {{
                throw new Error("Share button must be hidden on 2-role template");
            }}
            if (!ndaBtns.includes("Share")) {{
                throw new Error("Share button must be visible on 1-role active template");
            }}

            // Open Send Signature Request modal from Editable MSA
            const sendBtn = Array.from(msaRow.querySelectorAll("button")).find(
                (b) => b.textContent.trim() === "Send"
            );
            sendBtn.click();
            await waitFor(
                () => document.querySelector(".modal .o_sign_send_request_modal"),
                "Send Request modal"
            );
            const modalText = document.querySelector(".modal").textContent;
            if (!modalText.includes("Signing Order") || !modalText.includes("Valid Until")) {{
                throw new Error("Send Request modal missing Signing Order or Valid Until");
            }}
            const discardBtn = Array.from(
                document.querySelectorAll(".modal footer button")
            ).find((b) => b.textContent.trim() === "Discard");
            discardBtn.click();
            await waitFor(
                () => !document.querySelector(".modal .o_sign_send_request_modal"),
                "Send modal closed"
            );

            // Re-query rows after Kanban reload and open Share modal from Client NDA
            await waitFor(
                () =>
                    Array.from(document.querySelectorAll(".o_sign_tpl_row")).find((r) =>
                        r.textContent.includes("Client NDA")
                    ),
                "Client NDA row after reload"
            );
            const freshNda = Array.from(document.querySelectorAll(".o_sign_tpl_row")).find((r) =>
                r.textContent.includes("Client NDA")
            );
            const shareBtn = Array.from(freshNda.querySelectorAll("button")).find(
                (b) => b.textContent.trim() === "Share"
            );
            shareBtn.click();
            await waitFor(
                () => document.querySelector(".modal .o_field_CopyClipboardChar"),
                "Share Document modal"
            );
            const closeShareBtn = Array.from(
                document.querySelectorAll(".modal footer button")
            ).find((b) => b.textContent.trim() === "Close");
            closeShareBtn.click();
            await waitFor(
                () => !document.querySelector(".modal .o_field_CopyClipboardChar"),
                "Share modal closed"
            );

            // Re-query Editable MSA row and open Interactive PDF Template Editor
            const freshMsa = await waitFor(
                () =>
                    Array.from(document.querySelectorAll(".o_sign_tpl_row")).find((r) =>
                        r.textContent.includes("Editable MSA")
                    ),
                "Editable MSA row after reload"
            );
            freshMsa.querySelector("a").click();
            await waitFor(
                () => document.querySelector(".o_sign_editor_shell"),
                "Template Editor"
            );
            await waitForPaintedPdfCanvas("Painted Editor PDF.js canvas");
            const paletteTiles = document.querySelectorAll(
                ".o_sign_palette_grid .o_sign_field_tile"
            );
            if (paletteTiles.length < 14) {{
                throw new Error("Expected >= 14 field tiles, got " + paletteTiles.length);
            }}

            // Click placed field -> Properties Popover -> edit & Save
            const placedItem = await waitFor(
                () => document.querySelector(".o_sign_field_overlay"),
                "Placed field"
            );
            placedItem.click();
            const popover = await waitFor(
                () => document.querySelector(".o_sign_item_popover"),
                "Properties popover"
            );
            const phArea = popover.querySelector("textarea");
            if (phArea) {{
                phArea.value = "Updated Placeholder";
                phArea.dispatchEvent(new Event("input", {{ bubbles: true }}));
            }}
            popover.querySelector("button.btn-primary").click();
            await waitFor(
                () => !document.querySelector(".o_sign_item_popover"),
                "Popover closed"
            );

            console.log("test successful");
        }})().catch((err) => {{
            console.error(err);
            throw err;
        }});
        """
        self.browser_js(f"/odoo/action-{act_tpl.id}", js_tpl, login="admin", timeout=90)

        # Part 3: Configuration -> Fields lists all 14 built-in field types (A7)
        js_fields = f"""
        (async () => {{
            {WAIT_HELPER_JS}
            await waitFor(
                () =>
                    document.querySelectorAll(".o_list_view tbody tr.o_data_row").length >= 14,
                "14 built-in fields"
            );
            console.log("test successful");
        }})().catch((err) => {{
            console.error(err);
            throw err;
        }});
        """
        self.browser_js(f"/odoo/action-{act_fields.id}", js_fields, login="admin", timeout=60)
        self.assertTrue(fx["tpl_edit"].exists())

    def test_chrome_public_signer_adopt_complete_mobile_and_portal(self):
        fx = self._seed_ui_fixtures()
        req = fx["req_public"]
        signer = req.request_item_ids[0]
        public_url = f"/sign/document/{req.id}/{signer.access_token}"

        # 1. Unauthenticated public signer desktop flow (A6)
        js_public = f"""
        (async () => {{
            {WAIT_HELPER_JS}
            await waitFor(
                () => document.querySelector(".o_sign_public_header"),
                "Public Sign header"
            );
            const pubOptBtn = document.querySelector(".o_sign_public_header button.btn-primary");
            if (!pubOptBtn) {{
                throw new Error("Missing Options primary button on public signer header");
            }}
            const optBg = getComputedStyle(pubOptBtn).backgroundColor;
            if (!optBg || optBg === "rgba(0, 0, 0, 0)" || optBg === "transparent") {{
                throw new Error(
                    "Public signer Options button must have filled primary background, got: " +
                        optBg
                );
            }}
            await waitForPaintedPdfCanvas("Painted Public PDF.js canvas");
            const arrow = await waitFor(
                () => document.querySelector(".o_sign_arrow_ribbon"),
                "CLICK TO START arrow"
            );
            if (!arrow.textContent.toUpperCase().includes("START")) {{
                throw new Error("Expected CLICK TO START arrow, got: " + arrow.textContent);
            }}

            // Click Signature field -> Adopt Your Signature modal
            const sigBox = await waitFor(
                () => document.querySelector(".o_sign_field_overlay[data-item-type='signature']"),
                "Signature field box"
            );
            sigBox.click();

            const adoptModal = await waitFor(
                () => document.querySelector(".o_sign_adopt_modal"),
                "Adopt modal"
            );
            if (!adoptModal.textContent.includes("Adopt Your Signature")) {{
                throw new Error("Missing Adopt Your Signature title");
            }}
            if (!adoptModal.querySelector(".card-header .o_sign_frame_checkbox")) {{
                throw new Error("Frame checkbox must live inline in NameAndSignature card-header");
            }}
            const frameBoxSel =
                ".o_web_sign_signature_container.o_sign_frame_canvas_box.o_frame_enabled";
            if (!adoptModal.querySelector(frameBoxSel)) {{
                throw new Error("Security frame bracket must scope strictly to canvas box");
            }}
            await new Promise((r) => setTimeout(r, 400));
            const btns = Array.from(adoptModal.querySelectorAll("button"));
            const signBtn = btns.find((b) => b.textContent.trim() === "Sign");
            signBtn.click();
            await waitFor(
                () => !document.querySelector(".o_sign_adopt_modal"),
                "Adopt modal closed"
            );

            // Click Validate & Send Completed Document
            const validateBtn = await waitFor(
                () => document.querySelector(".o_sign_validate_banner_desktop:not([disabled])"),
                "Enabled Validate button"
            );
            validateBtn.click();

            // Verify It's signed! dialog and zero vendor upsell banners
            const tyModal = await waitFor(
                () => document.querySelector(".o_sign_thankyou_modal"),
                "Thank You modal"
            );
            const tyText = tyModal.textContent;
            if (!tyText.includes("It's signed!") || !tyText.includes("Download")) {{
                throw new Error("Thank You modal missing completion copy/Download");
            }}
            const low = tyText.toLowerCase();
            if (low.includes("start now") || low.includes("free trial")) {{
                throw new Error("Vendor upsell banner must not appear");
            }}

            console.log("test successful");
        }})().catch((err) => {{
            console.error(err);
            throw err;
        }});
        """
        self.browser_js(public_url, js_public, login=None, timeout=90)
        req.invalidate_recordset(["state"])
        self.assertEqual(req.state, "signed")

        # 2. Portal user /my/signatures & /my/signature/<id> (A8)
        portal_req = fx["req_portal"]
        portal_item = portal_req.request_item_ids[0]
        js_portal_list = """
        (async () => {
            if (!document.body.textContent.includes("Client NDA - Portal User")) {
                throw new Error("Portal /my/signatures missing assigned request");
            }
            console.log("test successful");
        })().catch((err) => {
            console.error(err);
            throw err;
        });
        """
        self.browser_js("/my/signatures", js_portal_list, login="portal_sign_ui_test", timeout=60)

        js_portal_detail = """
        (async () => {
            const txt = document.body.textContent;
            if (!txt.includes("Sign Now") || !txt.includes("Client NDA - Portal User")) {
                throw new Error("Portal detail page missing Sign Now or reference");
            }
            console.log("test successful");
        })().catch((err) => {
            console.error(err);
            throw err;
        });
        """
        self.browser_js(
            f"/my/signature/{portal_item.id}",
            js_portal_detail,
            login="portal_sign_ui_test",
            timeout=60,
        )

    def test_chrome_sign_settings_decline_delegate_and_shared_identify(self):
        fx = self._seed_ui_fixtures()
        act_settings = self.env.ref("sign.sign_config_settings_action")

        # 1. Verify Configuration -> Settings renders Sign Settings without vendor upsells (A7)
        js_settings = f"""
        (async () => {{
            {WAIT_HELPER_JS}
            await waitFor(
                () => document.querySelector(".app_settings_block[data-key='sign']"),
                "Sign Settings block"
            );
            const block = document.querySelector(".app_settings_block[data-key='sign']");
            const txt = block.textContent;
            for (const label of [
                "Sign Default Terms & Conditions",
                "Manage template access",
                "Signing certificate",
            ]) {{
                if (!txt.includes(label)) {{
                    throw new Error("Missing Sign setting: " + label);
                }}
            }}
            if (txt.toLowerCase().includes("buy credits")) {{
                throw new Error("Paid IAP credit link must not appear in Complete Sign settings");
            }}
            console.log("test successful");
        }})().catch((err) => {{
            console.error(err);
            throw err;
        }});
        """
        self.browser_js(f"/odoo/action-{act_settings.id}", js_settings, login="admin", timeout=60)

        # 2. Verify Shared Link public identification modal & completion (A8)
        shared_req = fx["req_shared"]
        shared_item = shared_req.request_item_ids[0]
        shared_url = f"/sign/document/{shared_req.id}/{shared_item.access_token}"
        js_shared = f"""
        (async () => {{
            {WAIT_HELPER_JS}
            await waitFor(
                () => document.querySelector(".o_sign_pdf_page_canvas"),
                "Shared PDF canvas"
            );
            // Fill Name text input
            const nameInput = await waitFor(
                () => document.querySelector(".o_sign_field_overlay[data-item-type='text'] input"),
                "Name input"
            );
            nameInput.value = "Alex Shared";
            nameInput.dispatchEvent(new Event("input", {{ bubbles: true }}));

            // Adopt signature
            const sigBox = document.querySelector(
                ".o_sign_field_overlay[data-item-type='signature']"
            );
            sigBox.click();
            const adoptModal = await waitFor(
                () => document.querySelector(".o_sign_adopt_modal"),
                "Adopt modal"
            );
            await new Promise((r) => setTimeout(r, 350));
            const signBtn = Array.from(adoptModal.querySelectorAll("button")).find(
                (b) => b.textContent.trim() === "Sign"
            );
            signBtn.click();
            await waitFor(() => !document.querySelector(".o_sign_adopt_modal"), "Adopt closed");

            // Click Validate -> Identify Yourself modal opens
            const valBtn = await waitFor(
                () => document.querySelector(".o_sign_validate_banner_desktop:not([disabled])"),
                "Validate button"
            );
            valBtn.click();
            const idModal = await waitFor(
                () =>
                    Array.from(document.querySelectorAll(".o_sign_modal_card")).find((el) =>
                        el.textContent.includes("Identify")
                    ),
                "Public Identify modal"
            );
            const inputs = idModal.querySelectorAll("input");
            inputs[0].value = "Alex Shared";
            inputs[0].dispatchEvent(new Event("input", {{ bubbles: true }}));
            inputs[1].value = "alex.shared@example.test";
            inputs[1].dispatchEvent(new Event("input", {{ bubbles: true }}));
            idModal.querySelector("button.btn-primary").click();

            await waitFor(
                () => document.querySelector(".o_sign_thankyou_modal"),
                "Shared completion modal"
            );
            console.log("test successful");
        }})().catch((err) => {{
            console.error(err);
            throw err;
        }});
        """
        self.browser_js(shared_url, js_shared, login=None, timeout=90)
        shared_req.invalidate_recordset(["state"])
        self.assertEqual(shared_req.state, "shared", "Shared link must remain reusable")

        # 3. Verify Options -> Delegate and Options -> Decline modals on public signer (A8)
        portal_req = fx["req_portal"]
        portal_item = portal_req.request_item_ids[0]
        del_url = f"/sign/document/{portal_req.id}/{portal_item.access_token}"
        js_decline = f"""
        (async () => {{
            {WAIT_HELPER_JS}
            await waitFor(
                () => document.querySelector(".o_sign_pdf_page_canvas"),
                "PDF canvas"
            );
            const optBtn = Array.from(
                document.querySelectorAll(".o_sign_public_header button")
            ).find((b) => b.textContent.includes("Options"));
            optBtn.click();
            const declineItem = await waitFor(
                () =>
                    Array.from(document.querySelectorAll(".o-dropdown-item")).find((el) =>
                        el.textContent.includes("Decline")
                    ),
                "Decline option"
            );
            declineItem.click();
            const decModal = await waitFor(
                () =>
                    Array.from(document.querySelectorAll(".o_sign_modal_card")).find((el) =>
                        el.textContent.includes("Decline")
                    ),
                "Decline modal"
            );
            const ta = decModal.querySelector("textarea");
            ta.value = "Need legal revision";
            ta.dispatchEvent(new Event("input", {{ bubbles: true }}));
            decModal.querySelector("button.btn-danger").click();
            await waitFor(
                () => document.body.textContent.toLowerCase().includes("declined"),
                "Declined confirmation banner"
            );
            console.log("test successful");
        }})().catch((err) => {{
            console.error(err);
            throw err;
        }});
        """
        self.browser_js(del_url, js_decline, login=None, timeout=90)
        portal_req.invalidate_recordset(["state"])
        self.assertEqual(portal_req.state, "canceled")

    def test_chrome_arabic_and_cmap_pdf_renders(self):
        """Arabic and CID/CMap PDFs must render in the Sign PDF.js canvas."""
        pdf_b64 = base64.b64encode(generate_arabic_cmap_pdf()).decode("ascii")
        role = self.env["sign.item.role"].create({"name": "Arabic Signer", "change_authorized": True})
        t_name = self.env.ref("sign.sign_item_type_name")
        t_sig = self.env.ref("sign.sign_item_type_signature")
        tpl = (
            self.env["sign.template"]
            .with_user(self.env.ref("base.user_admin"))
            .create_from_attachment_data(
                [{"name": "Arabic CMap Contract.pdf", "datas": pdf_b64}],
                active=True,
                name="Arabic CMap Contract",
            )
        )
        template = self.env["sign.template"].browse(tpl["id"])
        doc = template.document_ids[0]
        self.env["sign.item"].create(
            [
                {
                    "document_id": doc.id,
                    "type_id": t_name.id,
                    "responsible_id": role.id,
                    "page": 1,
                    "posX": 0.12,
                    "posY": 0.25,
                    "width": 0.28,
                    "height": 0.03,
                    "name": "Signer Name",
                },
                {
                    "document_id": doc.id,
                    "type_id": t_sig.id,
                    "responsible_id": role.id,
                    "page": 1,
                    "posX": 0.12,
                    "posY": 0.45,
                    "width": 0.30,
                    "height": 0.07,
                    "name": "Signature",
                },
            ]
        )
        partner = self.env["res.partner"].create(
            {"name": "Arabic Signer Partner", "email": "arabic.signer@example.test"}
        )
        req = self.env["sign.request"].create(
            {
                "template_id": template.id,
                "reference": "Arabic CMap Request",
                "request_item_ids": [(0, 0, {"role_id": role.id, "partner_id": partner.id})],
            }
        )
        signer = req.request_item_ids[0]
        public_url = f"/sign/document/{req.id}/{signer.access_token}"
        js = f"""
        (async () => {{
            {WAIT_HELPER_JS}
            await waitForPaintedPdfCanvas("Painted Arabic/CMap PDF.js canvas");
            const err = document.querySelector(".o_sign_pdf_error");
            if (err) {{
                throw new Error("PDF viewer reported an error: " + err.textContent);
            }}
            console.log("test successful");
        }})().catch((err) => {{
            console.error(err);
            throw err;
        }});
        """
        self.browser_js(public_url, js, login=None, timeout=90)

    def test_chrome_rtl_canvas_renders_helvetica_pdf_correctly(self):
        """Standard-font PDFs must render legibly even when the UI is RTL (issue #3).

        A canvas 2D context inherits CSS `direction` from its element; with
        `direction: rtl` (Arabic UI) PDF.js per-glyph `fillText` anchors each
        glyph at its right edge and the page turns into scrambled fragments
        ("INVOICE" -> "NVO CE"). The rendered pixels must be identical whether
        the surrounding UI is LTR or RTL.
        """
        pdf_b64 = base64.b64encode(generate_helvetica_invoice_pdf()).decode("ascii")
        role = self.env["sign.item.role"].create(
            {"name": "RTL Invoice Signer", "change_authorized": True}
        )
        tpl = (
            self.env["sign.template"]
            .with_user(self.env.ref("base.user_admin"))
            .create_from_attachment_data(
                [{"name": "Helvetica Invoice.pdf", "datas": pdf_b64}],
                active=True,
                name="Helvetica Invoice",
            )
        )
        template = self.env["sign.template"].browse(tpl["id"])
        partner = self.env["res.partner"].create(
            {"name": "RTL Invoice Partner", "email": "rtl.invoice@example.test"}
        )
        req = self.env["sign.request"].create(
            {
                "template_id": template.id,
                "reference": "RTL Invoice Request",
                "request_item_ids": [(0, 0, {"role_id": role.id, "partner_id": partner.id})],
            }
        )
        signer = req.request_item_ids[0]
        public_url = f"/sign/document/{req.id}/{signer.access_token}"
        js = """
        (async () => {
            __WAIT_HELPER__
            const canvas = await waitForPaintedPdfCanvas("Painted Helvetica PDF.js canvas");
            const hashCanvas = () => {
                const ctx = canvas.getContext("2d");
                const data = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
                let hash = 2166136261;
                let nonWhite = 0;
                for (let i = 0; i < data.length; i += 4) {
                    if (data[i] < 245 || data[i + 1] < 245 || data[i + 2] < 245) {
                        nonWhite++;
                    }
                    hash ^= data[i] | (data[i + 1] << 8) | (data[i + 2] << 16) | (data[i + 3] << 24);
                    hash = Math.imul(hash, 16777619);
                }
                return { hash: hash >>> 0, nonWhite };
            };
            const headingGeometry = () => {
                // "INVOICE" is drawn at x=64pt, baseline y=792-90=702pt, 22pt
                // Helvetica-Bold. Its ink must start at ~64pt from the left.
                const ctx = canvas.getContext("2d");
                const data = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
                const sx = canvas.width / 612;
                const sy = canvas.height / 792;
                const top = Math.max(0, Math.round((90 - 24) * sy));
                const bottom = Math.min(canvas.height, Math.round((90 + 8) * sy));
                let left = null;
                for (let y = top; y < bottom; y++) {
                    for (let x = 0; x < canvas.width; x++) {
                        const i = (y * canvas.width + x) * 4;
                        if (data[i] < 128 && data[i + 1] < 128 && data[i + 2] < 128) {
                            if (left === null || x < left) {
                                left = x;
                            }
                        }
                    }
                }
                return { left, expected: 64 * sx };
            };
            const base = hashCanvas();
            const baseGeo = headingGeometry();
            if (base.nonWhite < 200) {
                throw new Error("Helvetica PDF canvas is blank: " + JSON.stringify(base));
            }
            if (baseGeo.left === null || Math.abs(baseGeo.left - baseGeo.expected) > 6) {
                throw new Error(
                    "LTR baseline 'INVOICE' heading misplaced: " + JSON.stringify(baseGeo)
                );
            }
            // Force the RTL UI direction (as inherited by the canvas inside the
            // Arabic web client) and trigger a real re-render of the same canvas.
            document.documentElement.dir = "rtl";
            document.documentElement.lang = "ar";
            // Blank the canvas so the wait below can only succeed once the
            // resize-triggered re-render has actually repainted it under RTL.
            const ctx = canvas.getContext("2d");
            ctx.fillStyle = "#ffffff";
            ctx.fillRect(0, 0, canvas.width, canvas.height);
            if (hashCanvas().nonWhite !== 0) {
                throw new Error("Failed to blank canvas before RTL re-render");
            }
            window.dispatchEvent(new Event("resize"));
            try {
                await waitFor(
                    () => {
                        const cur = hashCanvas();
                        return cur.nonWhite >= 200 && cur.hash === base.hash;
                    },
                    "RTL canvas matching the LTR baseline",
                    15000
                );
            } catch (err) {
                const cur = hashCanvas();
                const geo = headingGeometry();
                throw new Error(
                    "Canvas rendering changes under RTL direction (garbled glyphs): " +
                        "baseline=" + JSON.stringify(base) +
                        " rtl=" + JSON.stringify(cur) +
                        " rtlHeading=" + JSON.stringify(geo)
                );
            }
            console.log("test successful");
        })().catch((err) => {
            console.error(err);
            throw err;
        });
        """.replace("__WAIT_HELPER__", WAIT_HELPER_JS)
        self.browser_js(public_url, js, login=None, timeout=90)

    def test_chrome_pooled_values_refusal_dialog_and_missing_template_fallback(self):
        fx = self._seed_ui_fixtures()
        t_text = self.env.ref("sign.sign_item_type_text")
        admin_partner = self.env.ref("base.user_admin").partner_id

        # Build a public 2-role request whose text item carries a long pooled value
        # (completed by signer A) so signer B's page pools it (R17).
        pdf_b64 = base64.b64encode(generate_sample_contract_pdf("Pooled PDF")).decode("ascii")
        res_pool = self.env["sign.template"].create_from_attachment_data(
            [{"name": "Pooled.pdf", "datas": pdf_b64}], active=True, name="Pooled UI Template"
        )
        tpl_pool = self.env["sign.template"].browse(res_pool["id"])
        doc_pool = tpl_pool.document_ids[0]
        role_a = self.env["sign.item.role"].create({"name": "Pool Signer A"})
        role_b = self.env["sign.item.role"].create({"name": "Pool Signer B"})
        long_text = "Long pooled value " + ("X" * 1200)
        item_a = self.env["sign.item"].create(
            {
                "document_id": doc_pool.id,
                "type_id": t_text.id,
                "responsible_id": role_a.id,
                "page": 1,
                "posX": 0.1,
                "posY": 0.2,
                "width": 0.35,
                "height": 0.05,
                "name": "Pool A",
            }
        )
        self.env["sign.item"].create(
            {
                "document_id": doc_pool.id,
                "type_id": t_text.id,
                "responsible_id": role_b.id,
                "page": 1,
                "posX": 0.1,
                "posY": 0.35,
                "width": 0.35,
                "height": 0.05,
                "name": "Pool B",
            }
        )
        pool_req = self.env["sign.request"].create(
            {
                "template_id": tpl_pool.id,
                "reference": "Pooled UI Request",
                "request_item_ids": [
                    (0, 0, {"role_id": role_a.id, "partner_id": admin_partner.id}),
                    (
                        0,
                        0,
                        {
                            "role_id": role_b.id,
                            "partner_id": fx["portal_user"].partner_id.id,
                        },
                    ),
                ],
            }
        )
        a_item = pool_req.request_item_ids.filtered(lambda i: i.role_id == role_a)
        b_item = pool_req.request_item_ids.filtered(lambda i: i.role_id == role_b)
        a_item.sign({str(item_a.id): long_text})
        b_url = f"/sign/document/{pool_req.id}/{b_item.sudo().access_token}"

        # Backend page: exactly one hidden pool input (sanitised without raw long value)
        self.authenticate(None, None)
        page_resp = self.url_open(b_url)
        self.assertEqual(page_resp.status_code, 200)
        page_html = page_resp.text
        self.assertEqual(page_html.count("o_sign_value_pool_input_info"), 1)
        self.assertIn("value_ref", page_html)

        js_pool = """
        (async () => {
            const waitFor = (fn, label, ms = 18000) =>
                new Promise((resolve, reject) => {
                    const start = Date.now();
                    const tick = () => {
                        const res = fn();
                        if (res) return resolve(res);
                        if (Date.now() - start > ms) {
                            return reject(new Error("Timeout waiting for " + label));
                        }
                        setTimeout(tick, 120);
                    };
                    tick();
                });
            await waitFor(
                () => document.querySelector(".o_sign_public_header"),
                "Public header"
            );
            await waitFor(
                () =>
                    document.querySelectorAll(".o_sign_field_overlay").length >= 2,
                "Signer field overlays"
            );
            const payload = window.__SIGN_PUBLIC_PAYLOAD__ || {};
            const allItems = (payload.documents || []).flatMap((d) => d.items || []);
            const pooledItem = allItems.find((it) => it.placeholder === "Pool A");
            if (!pooledItem) {
                throw new Error("Missing pooled text item on signer page");
            }
            if ("value_ref" in pooledItem || "frame_value_ref" in pooledItem) {
                throw new Error("Pooled reference attribute was not removed after resolution");
            }
            const overlays = Array.from(document.querySelectorAll(".o_sign_field_overlay"));
            const resolvedOverlay = overlays.find((el) =>
                el.textContent.includes("Long pooled value ")
            );
            if (!resolvedOverlay) {
                throw new Error("Client did not resolve the pooled value onto the signer overlay");
            }
            console.log("test successful");
        })().catch((err) => {
            console.error(err);
            throw err;
        });
        """
        self.browser_js(b_url, js_pool, login=None, timeout=90)

        # Declining from the public signer options menu opens the refusal-titled
        # dialog with its message and close button; Close dismisses it (R20).
        decline_req = self.env["sign.request"].create(
            {
                "template_id": fx["tpl_single"].id,
                "reference": "Refusal Dialog UI",
                "request_item_ids": [
                    (
                        0,
                        0,
                        {
                            "role_id": self.env.ref("sign.sign_item_role_default").id,
                            "partner_id": fx["portal_user"].partner_id.id,
                        },
                    )
                ],
            }
        )
        decline_item = decline_req.request_item_ids[0]
        decline_url = f"/sign/document/{decline_req.id}/{decline_item.sudo().access_token}"
        js_refusal = """
        (async () => {
            const waitFor = (fn, label, ms = 18000) =>
                new Promise((resolve, reject) => {
                    const start = Date.now();
                    const tick = () => {
                        const res = fn();
                        if (res) return resolve(res);
                        if (Date.now() - start > ms) {
                            return reject(new Error("Timeout waiting for " + label));
                        }
                        setTimeout(tick, 120);
                    };
                    tick();
                });
            await waitFor(
                () => document.querySelector(".o_sign_pdf_page_canvas"),
                "Refusal PDF canvas"
            );
            const optBtn = Array.from(
                document.querySelectorAll(".o_sign_public_header button")
            ).find((b) => b.textContent.includes("Options"));
            optBtn.click();
            const declineItem = await waitFor(
                () =>
                    Array.from(document.querySelectorAll(".o-dropdown-item")).find((el) =>
                        el.textContent.includes("Decline")
                    ),
                "Decline option"
            );
            declineItem.click();
            const decModal = await waitFor(
                () =>
                    Array.from(document.querySelectorAll(".o_sign_modal_card")).find((el) =>
                        el.textContent.includes("Decline")
                    ),
                "Decline modal"
            );
            const ta = decModal.querySelector("textarea");
            ta.value = "Not agreed";
            ta.dispatchEvent(new Event("input", { bubbles: true }));
            decModal.querySelector("button.btn-danger").click();
            const refused = await waitFor(
                () => document.querySelector(".o_sign_refused_modal"),
                "Refusal dialog"
            );
            if (!refused.textContent.includes("Signature declined")) {
                throw new Error("Refusal dialog title missing");
            }
            if (!refused.textContent.includes("declined to sign")) {
                throw new Error("Refusal dialog message missing");
            }
            refused.querySelector("button.btn-secondary").click();
            await waitFor(
                () => !document.querySelector(".o_sign_refused_modal"),
                "Refusal dialog closed"
            );
            console.log("test successful");
        })().catch((err) => {
            console.error(err);
            throw err;
        });
        """
        self.browser_js(decline_url, js_refusal, login=None, timeout=90)
        decline_req.invalidate_recordset(["state"])
        self.assertEqual(decline_req.state, "canceled")

        # Backend template action on a deleted template shows the warning and returns
        # to the templates kanban (R19).
        res_del = self.env["sign.template"].create_from_attachment_data(
            [{"name": "Delete Me.pdf", "datas": pdf_b64}],
            active=True,
            name="Delete Me Template",
        )
        deleted_id = res_del["id"]
        self.env["sign.template"].browse(deleted_id).unlink()
        js_missing = """
        (async () => {
            const waitFor = (fn, label, ms = 18000) =>
                new Promise((resolve, reject) => {
                    const start = Date.now();
                    const tick = () => {
                        const res = fn();
                        if (res) return resolve(res);
                        if (Date.now() - start > ms) {
                            return reject(new Error("Timeout waiting for " + label));
                        }
                        setTimeout(tick, 120);
                    };
                    tick();
                });
            await waitFor(
                () =>
                    document.querySelector(".o_sign_tpl_row") ||
                    document.querySelector(".o_list_view"),
                "Templates kanban"
            );
            const env = odoo.__WOWL_DEBUG__.root.env;
            env.services.action.doAction({
                type: "ir.actions.client",
                tag: "sign.Template",
                context: { id: __DELETED_ID__ },
            }).catch(() => {});
            await waitFor(
                () =>
                    Array.from(document.querySelectorAll(".o_notification")).some((n) =>
                        n.textContent.includes("no longer exists")
                    ),
                "Missing template warning notification"
            );
            await waitFor(
                () =>
                    document.querySelector(".o_sign_tpl_row") ||
                    document.querySelector(".o_list_view"),
                "Returned to templates kanban"
            );
            if (document.querySelector(".o_sign_editor_shell")) {
                throw new Error("Template editor must not remain open for a deleted template");
            }
            console.log("test successful");
        })().catch((err) => {
            console.error(err);
            throw err;
        });
        """.replace("__DELETED_ID__", str(deleted_id))
        act_tpl = self.env.ref("sign.sign_template_action")
        self.browser_js(f"/odoo/action-{act_tpl.id}", js_missing, login="admin", timeout=90)
