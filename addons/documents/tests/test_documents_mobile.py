# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
# ruff: noqa: E501
import base64

from odoo import Command
from odoo.tests.common import HttpCase, tagged

PNG_1X1 = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01"
    b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)

JS_HELPERS = """
const waitFor = async (fn, label, ms = 40000) => {
    const end = Date.now() + ms;
    while (Date.now() < end) {
        const res = fn();
        if (res) return res;
        await new Promise((r) => setTimeout(r, 120));
    }
    throw new Error("Timeout waiting for " + label);
};
const check = (ok, message) => {
    if (!ok) throw new Error(message);
};
const checkInViewport = (el, label) => {
    check(el, label + " is missing");
    const cs = getComputedStyle(el);
    check(cs.display !== "none" && cs.visibility !== "hidden", label + " is hidden");
    const r = el.getBoundingClientRect();
    check(r.width > 0 && r.height > 0, label + " has no size: " + JSON.stringify(r));
    check(r.left >= -1 && r.right <= window.innerWidth + 1, label + " is clipped: " + JSON.stringify(r));
    return r;
};
const noPageOverflow = (label) => {
    const iw = window.innerWidth;
    check(document.documentElement.scrollWidth <= iw + 1, label + ": document overflow " + document.documentElement.scrollWidth + " > " + iw);
    check(document.body.scrollWidth <= iw + 1, label + ": body overflow " + document.body.scrollWidth + " > " + iw);
};
const findCard = (name) => [...document.querySelectorAll(".o_docs_file_card")].find(
    (card) => (card.querySelector(".o_docs_card_name")?.textContent || "").trim() === name
);
const waitWorkspace = async () => {
    await waitFor(() => document.querySelector(".o_docs_workspace"), "documents workspace");
    await waitFor(() => document.querySelectorAll(".o_docs_file_card").length >= 7, "document cards");
};
const openCardPreview = async (name) => {
    const card = await waitFor(() => findCard(name), "card " + name);
    card.querySelector(".o_docs_card_preview").click();
    await waitFor(() => document.querySelector(".o_docs_preview_overlay"), "preview overlay for " + name);
};
const closePreview = async () => {
    const btn = await waitFor(() => document.querySelector(".o_docs_preview_close"), "preview close button");
    btn.click();
    await waitFor(() => !document.querySelector(".o_docs_preview_overlay"), "preview closed");
};
const checkCardsBasics = async (rtl) => {
    const cards = [...document.querySelectorAll(".o_docs_file_card")];
    check(cards.length >= 7, "expected at least 7 cards, got " + cards.length);
    for (const card of cards) {
        card.scrollIntoView({ block: "center" });
        await new Promise((r) => setTimeout(r, 80));
        const cr = card.getBoundingClientRect();
        check(cr.left >= -1 && cr.right <= window.innerWidth + 1, "card outside viewport: " + JSON.stringify(cr));
        const star = card.querySelector(".o_docs_star_btn");
        check(star, "star button missing on " + (card.querySelector(".o_docs_card_name")?.textContent || ""));
        const sr = star.getBoundingClientRect();
        check(sr.width > 0 && sr.height > 0, "star button has no size");
        const pr = card.querySelector(".o_docs_card_preview").getBoundingClientRect();
        check(sr.left >= pr.left - 1 && sr.right <= pr.right + 1 && sr.top >= pr.top - 1 && sr.bottom <= pr.bottom + 1, "star outside card preview: " + JSON.stringify(sr));
        check(sr.left >= -1 && sr.right <= window.innerWidth + 1, "star outside viewport: " + JSON.stringify(sr));
        const hit = document.elementFromPoint(sr.left + sr.width / 2, sr.top + sr.height / 2);
        check(hit && hit.closest(".o_docs_star_btn") === star, "star button not hit-testable (covered?)");
        const titleCol = card.querySelector(".o_docs_card_title_col");
        const icons = card.querySelector(".o_docs_card_icons");
        const tr = titleCol.getBoundingClientRect();
        const ir = icons.getBoundingClientRect();
        check(ir.left >= tr.right - 2, "card icons not to the right of the title: icons " + JSON.stringify(ir) + " title " + JSON.stringify(tr));
        const nameEl = card.querySelector(".o_docs_card_name");
        const nr = nameEl.getBoundingClientRect();
        const range = document.createRange();
        range.selectNodeContents(nameEl);
        const rr = range.getBoundingClientRect();
        if (rtl) {
            check(rr.right >= nr.right - 8, "RTL card title text not right-aligned: text " + JSON.stringify(rr) + " col " + JSON.stringify(nr));
        } else {
            check(rr.left <= nr.left + 8, "LTR card title text not left-aligned: text " + JSON.stringify(rr) + " col " + JSON.stringify(nr));
        }
    }
};
const checkFiletypeTiles = async () => {
    const docx = findCard("Mobile Note.docx");
    check(docx, "DOCX card missing from workspace");
    const docxTile = docx?.querySelector(".o_docs_filetype_tile");
    check(docxTile, "DOCX card lacks a file-type tile");
    check(docxTile.getAttribute("data-extension") === "docx", "DOCX tile extension: " + docxTile.getAttribute("data-extension"));
    check((docxTile.querySelector(".o_docs_filetype_ext")?.textContent || "").trim() === "DOCX", "DOCX tile label");
    check(Boolean(docxTile.querySelector(".o_docs_filetype_icon")?.getAttribute("data-icon")), "DOCX tile icon");
    const zip = findCard("Mobile Archive.zip");
    const zipTile = zip?.querySelector(".o_docs_filetype_tile");
    check(zipTile && zipTile.getAttribute("data-extension") === "zip", "ZIP card lacks a file-type tile");
    check((zipTile.querySelector(".o_docs_filetype_ext")?.textContent || "").trim() === "ZIP", "ZIP tile label");
    check(zipTile.querySelector(".o_docs_filetype_icon")?.getAttribute("data-icon") === "archive", "ZIP tile icon");
    const pdf = findCard("Mobile Card.pdf");
    const img = pdf?.querySelector("img.o_docs_thumb_img");
    check(img && img.getAttribute("src").includes("/documents/thumbnail/"), "PDF card thumbnail source preserved");
    check(!pdf.querySelector(".o_docs_filetype_tile"), "PDF card must keep the thumbnail, not a file-type tile");
    const xlsx = findCard("Mobile Sheet.xlsx");
    check((xlsx?.querySelector(".o_docs_xlsx_badge")?.textContent || "").trim() === "X", "XLSX badge preserved");
    const csv = findCard("Mobile Data.csv");
    check(Boolean(csv?.querySelector(".o_docs_csv_preview")), "CSV preview preserved");
    const url = findCard("Mobile Link");
    check(Boolean(url?.querySelector(".o_docs_url_link")), "URL card preserved");
    // Issue #3 follow-up: the image document without a stored thumbnail gets a generated
    // thumbnail persisted server-side, so its card shows the real image thumbnail.
    const photo = findCard("Mobile Photo.png");
    const photoImg = await waitFor(() => photo?.querySelector("img.o_docs_thumb_img"), "PNG generated thumbnail");
    check(photoImg.getAttribute("src").includes("/documents/thumbnail/"), "PNG thumbnail source: " + photoImg.getAttribute("src"));
    await waitFor(() => photoImg.complete && photoImg.naturalWidth > 0, "loaded PNG thumbnail");
    check(!photo.querySelector(".o_docs_filetype_tile"), "PNG card should show the thumbnail, not a file-type tile");
};
"""


@tagged("post_install", "-at_install")
class TestDocumentsMobileUi(HttpCase):
    """Issue #3: Documents at 390x844 in LTR and RTL, and the desktop >= 992 guard."""

    def _create_docs(self):
        inbox = self.env.ref("documents.document_inbox_folder")
        Model = self.env["documents.document"].with_context(documents_skip_audit=True)
        Model.create({"name": "Mobile Link", "type": "url", "url": "https://example.com/mobile", "folder_id": inbox.id})
        Model.create({"name": "Mobile Archive.zip", "type": "binary", "folder_id": inbox.id, "raw": b"PK\x03\x04zip", "mimetype": "application/zip"})
        Model.create({"name": "Mobile Data.csv", "type": "binary", "folder_id": inbox.id, "raw": b"a,b\n1,2\n", "mimetype": "text/csv"})
        Model.create({"name": "Mobile Sheet.xlsx", "type": "binary", "folder_id": inbox.id, "raw": b"PK\x03\x04xlsx", "mimetype": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"})
        Model.create({"name": "Mobile Note.docx", "type": "binary", "folder_id": inbox.id, "raw": b"docx-body", "mimetype": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"})
        Model.create({"name": "Mobile Photo.png", "type": "binary", "folder_id": inbox.id, "raw": PNG_1X1, "mimetype": "image/png"})
        pdf = Model.create({"name": "Mobile Card.pdf", "type": "binary", "folder_id": inbox.id, "raw": b"%PDF-1.4\n% minimal\n", "mimetype": "application/pdf"})
        pdf.write({"thumbnail": base64.b64encode(PNG_1X1).decode()})

    def _run_js(self, body, login="admin"):
        code = "(async () => {" + JS_HELPERS + body + "\nconsole.log('test successful');\n})().catch((err) => console.error(err));"
        self.browser_js("/odoo/documents", code, login=login, timeout=150)

    def test_mobile_ltr_workspace_info_and_preview(self):
        self.browser_size = "390x844"
        self.touch_enabled = True
        self._create_docs()
        body = """
    await waitWorkspace();
    noPageOverflow("initial");
    // C1: every topbar control is visible and inside the 390px viewport.
    const topSelectors = [
        ".o_docs_new_btn",
        ".o_docs_folder_picker",
        ".o_docs_mobile_overflow_btn",
        ".o_docs_pager_btns",
        ".o_docs_view_switcher",
        ".o_docs_info_toggle",
    ];
    for (const sel of topSelectors) {
        checkInViewport(document.querySelector(sel), "topbar control " + sel);
    }
    const viewBtns = [...document.querySelectorAll(".o_docs_view_switcher .o_switch_view")];
    check(viewBtns.length === 3, "expected 3 view buttons, got " + viewBtns.length);
    for (const btn of viewBtns) checkInViewport(btn, "view button " + btn.title);
    // Every view button is clickable on mobile.
    document.querySelector(".o_docs_view_switcher .o_list").click();
    await waitFor(() => document.querySelector(".o_docs_list_table"), "list view");
    noPageOverflow("list view");
    document.querySelector(".o_docs_view_switcher .o_activity").click();
    await waitFor(() => [...document.querySelectorAll(".o_docs_list_table th")].some((th) => th.textContent.includes("Upload Document")), "activity view");
    noPageOverflow("activity view");
    document.querySelector(".o_docs_view_switcher .o_kanban").click();
    await waitFor(() => document.querySelector(".o_docs_file_grid"), "kanban view");
    await waitFor(() => document.querySelectorAll(".o_docs_file_card").length >= 7, "cards back");
    noPageOverflow("kanban view");
    // C1: Info opens a full-screen details overlay with a working close control.
    document.querySelector(".o_docs_info_toggle").click();
    const panel = await waitFor(() => document.querySelector(".o_docs_right_panel"), "mobile details overlay");
    const pr = panel.getBoundingClientRect();
    check(pr.left >= -1 && pr.right <= window.innerWidth + 1 && pr.top >= -1 && pr.bottom <= window.innerHeight + 1, "details overlay outside viewport: " + JSON.stringify(pr));
    check(pr.width >= window.innerWidth - 2, "details overlay not full width: " + pr.width);
    check(pr.height >= window.innerHeight - 2, "details overlay not full height: " + pr.height);
    const panelClose = await waitFor(() => panel.querySelector(".o_docs_details_close"), "details close button");
    checkInViewport(panelClose, "details close button");
    panelClose.click();
    await waitFor(() => !document.querySelector(".o_docs_right_panel"), "details overlay closed");
    noPageOverflow("after details close");
    // C3/C4: cards, star visibility, file-type tiles and preserved previews.
    await checkCardsBasics(false);
    await checkFiletypeTiles();
    noPageOverflow("cards");
    // C2/C3: PDF preview: close, compact pinned action, full-width viewer, top nav.
    await openCardPreview("Mobile Card.pdf");
    const closeBtn = await waitFor(() => document.querySelector(".o_docs_preview_close"), "preview close button");
    const cr = checkInViewport(closeBtn, "preview close button");
    const closeHit = document.elementFromPoint(cr.left + cr.width / 2, cr.top + cr.height / 2);
    check(closeHit && closeHit.closest(".o_docs_preview_close") === closeBtn, "preview close button covered");
    const pinned = document.querySelector(".o_docs_preview_actions .o_docs_pinned_btn");
    check(pinned, "pinned action missing");
    check((pinned.textContent || "").includes("Send to Finance"), "pinned action text: " + pinned.textContent);
    const pinR = checkInViewport(pinned, "pinned action");
    check(pinR.height <= 40, "pinned action is too tall (wraps): " + pinR.height);
    check(getComputedStyle(pinned).whiteSpace === "nowrap", "pinned action must stay on one line");
    check(pinR.width <= window.innerWidth * 0.55, "pinned action too wide: " + pinR.width);
    for (const btn of document.querySelectorAll(".o_docs_preview_actions .btn")) {
        checkInViewport(btn, "preview action " + (btn.textContent || "").trim());
    }
    check(getComputedStyle(document.querySelector(".o_docs_preview_actions .o_docs_action_label")).display === "none", "mobile action labels should collapse to icons");
    const frame = await waitFor(() => document.querySelector(".o_docs_preview_frame"), "PDF iframe");
    const fr = frame.getBoundingClientRect();
    check(fr.width >= window.innerWidth - 2, "PDF viewer not full width: " + fr.width);
    check(fr.left <= 1 && fr.right >= window.innerWidth - 1, "PDF viewer not edge-to-edge: " + JSON.stringify(fr));
    const bar = document.querySelector(".o_docs_preview_bar").getBoundingClientRect();
    const navbar = document.querySelector(".o_docs_preview_navbar");
    check(navbar, "preview nav bar missing");
    const nr = navbar.getBoundingClientRect();
    check(nr.top >= bar.bottom - 1, "prev/next not below the preview bar: " + JSON.stringify(nr) + " bar " + JSON.stringify(bar));
    check(nr.bottom <= window.innerHeight / 2, "prev/next not in the top area: " + JSON.stringify(nr));
    checkInViewport(document.querySelector(".o_docs_preview_nav.o_prev"), "previous button");
    checkInViewport(document.querySelector(".o_docs_preview_nav.o_next"), "next button");
    check([...document.querySelectorAll(".o_docs_nav_icon")].every((i) => getComputedStyle(i).transform === "none"), "LTR chevrons must not be mirrored");
    await closePreview();
    // C2: image viewer is full width and prev/next navigate in both directions.
    await openCardPreview("Mobile Photo.png");
    const previewImg = await waitFor(() => document.querySelector(".o_docs_preview_img"), "image viewer");
    const ir = previewImg.getBoundingClientRect();
    check(ir.left >= -1 && ir.right <= window.innerWidth + 1, "image viewer outside viewport: " + JSON.stringify(ir));
    check(getComputedStyle(previewImg).maxWidth === "100%", "image viewer max-width not 100%: " + getComputedStyle(previewImg).maxWidth);
    const fnameBefore = document.querySelector(".o_docs_preview_fname").textContent.trim();
    document.querySelector(".o_docs_preview_nav.o_next").click();
    await waitFor(() => document.querySelector(".o_docs_preview_fname").textContent.trim() !== fnameBefore, "next document");
    noPageOverflow("after next");
    document.querySelector(".o_docs_preview_nav.o_prev").click();
    await waitFor(() => document.querySelector(".o_docs_preview_fname").textContent.trim() === fnameBefore, "previous document");
    await closePreview();
    // C2/C4: non-PDF/non-image fallback preview fits 390px.
    await openCardPreview("Mobile Note.docx");
    const docxFallback = await waitFor(() => document.querySelector(".o_docs_preview_fallback"), "DOCX fallback card");
    const dfb = docxFallback.getBoundingClientRect();
    check(dfb.left >= -1 && dfb.right <= window.innerWidth + 1 && dfb.width <= window.innerWidth, "DOCX fallback outside 390px: " + JSON.stringify(dfb));
    noPageOverflow("DOCX preview");
    await closePreview();
"""
        self._run_js(body)

    def _rtl_user(self):
        self.env["res.lang"]._activate_lang("ar_001")
        lang = self.env["res.lang"].with_context(active_test=False).search([("code", "=", "ar_001")], limit=1)
        self.assertTrue(lang, "Arabic (ar_001) language must exist in the test database")
        if not lang.active:
            lang.active = True
        admin = self.env.ref("base.user_admin")
        login = "docs_mobile_rtl_user"
        user = self.env["res.users"].create(
            {
                "name": "Docs Mobile RTL",
                "login": login,
                "password": login,
                "group_ids": [Command.set(admin.group_ids.ids)],
            }
        )
        user.partner_id.lang = "ar_001"
        self.assertEqual(user.lang, "ar_001")
        return login

    def test_mobile_rtl_cards_and_preview(self):
        self.browser_size = "390x844"
        self.touch_enabled = True
        login = self._rtl_user()
        self._create_docs()
        body = """
    await waitWorkspace();
    await waitFor(() => document.body.classList.contains("o_rtl"), "RTL body class o_rtl");
    const row = document.querySelector(".o_docs_file_card .o_docs_card_title_row");
    check(getComputedStyle(row).direction === "rtl", "RTL direction not applied to cards: " + getComputedStyle(row).direction);
    noPageOverflow("RTL initial");
    await checkCardsBasics(true);
    await checkFiletypeTiles();
    noPageOverflow("RTL cards");
    await openCardPreview("Mobile Card.pdf");
    const closeBtn = await waitFor(() => document.querySelector(".o_docs_preview_close"), "preview close button");
    checkInViewport(closeBtn, "RTL preview close button");
    const pinned = document.querySelector(".o_docs_preview_actions .o_docs_pinned_btn");
    check(pinned && (pinned.textContent || "").trim().length > 0, "RTL pinned action missing");
    const pinR = checkInViewport(pinned, "RTL pinned action");
    check(pinR.height <= 40, "RTL pinned action too tall: " + pinR.height);
    const frame = await waitFor(() => document.querySelector(".o_docs_preview_frame"), "RTL PDF iframe");
    const fr = frame.getBoundingClientRect();
    check(fr.width >= window.innerWidth - 2 && fr.left <= 1 && fr.right >= window.innerWidth - 1, "RTL PDF viewer not full width: " + JSON.stringify(fr));
    const bar = document.querySelector(".o_docs_preview_bar").getBoundingClientRect();
    const navbar = document.querySelector(".o_docs_preview_navbar");
    check(navbar, "RTL preview nav bar missing");
    const nr = navbar.getBoundingClientRect();
    check(nr.top >= bar.bottom - 1 && nr.bottom <= window.innerHeight / 2, "RTL prev/next not in the top area: " + JSON.stringify(nr));
    for (const icon of document.querySelectorAll(".o_docs_nav_icon")) {
        const transform = getComputedStyle(icon).transform;
        check(transform.startsWith("matrix(-1"), "RTL chevron not mirrored: " + transform);
    }
    await closePreview();
    noPageOverflow("RTL after preview");
"""
        self._run_js(body, login=login)

    def test_desktop_layout_unchanged(self):
        self.browser_size = "1366x768"
        self.touch_enabled = False
        self._create_docs()
        body = """
    await waitWorkspace();
    const viewBtns = [...document.querySelectorAll(".o_docs_view_switcher .o_switch_view")];
    check(viewBtns.length === 3 && viewBtns.every((b) => b.getBoundingClientRect().width > 0), "desktop view buttons");
    const panel = await waitFor(() => document.querySelector(".o_docs_right_panel"), "desktop details panel");
    const pr = panel.getBoundingClientRect();
    check(pr.width >= 400 && pr.width <= 620, "desktop panel width changed: " + pr.width);
    check(pr.height <= window.innerHeight - 40, "desktop panel became full height: " + pr.height);
    check(pr.left > 0, "desktop panel should stay inline, not overlay: " + JSON.stringify(pr));
    check(getComputedStyle(panel).position !== "fixed", "desktop panel must not be fixed");
    check(getComputedStyle(document.querySelector(".o_docs_details_close")).display === "none", "desktop details close must stay hidden");
    await openCardPreview("Mobile Card.pdf");
    const frame = await waitFor(() => document.querySelector(".o_docs_preview_frame"), "desktop PDF iframe");
    check(getComputedStyle(frame).maxWidth === "760px", "desktop PDF max-width changed: " + getComputedStyle(frame).maxWidth);
    const nav = document.querySelector(".o_docs_preview_nav.o_prev") || document.querySelector(".o_docs_preview_nav.o_next");
    check(nav, "desktop nav button missing");
    check(nav.getBoundingClientRect().top > window.innerHeight * 0.3, "desktop prev/next should keep mid-height placement: " + JSON.stringify(nav.getBoundingClientRect()));
    await closePreview();
"""
        self._run_js(body)
