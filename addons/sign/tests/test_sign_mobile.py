# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
# ruff: noqa: E501
"""Issue #3 mobile layout regression tests (390x844, Chrome, LTR + real Arabic RTL).

Covers:
- C1: Templates library Kanban cards stack cleanly at 390px (no single-letter
  title wrapping, actions on their own row, star/menu visible, no overflow).
- C2: Template Editor mobile breadcrumb/back control (RTL-aware arrow, returns
  to Templates via onBackToTemplates, Send split + cog usable, no topbar overflow).
- C3: Template Editor PDF page centered/full-width fit, no horizontal clipping,
  and the full last page reachable above the collapsed mobile bottom sheet.
- C4: LTR/RTL parity; no horizontal page overflow.
"""
import base64
import io

from odoo.tests import HttpCase, tagged


def generate_two_page_contract_pdf(title="Mobile Contract"):
    """2-page PDF so the last page can be checked for visibility above the sheet."""
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas as rl_canvas

    buf = io.BytesIO()
    canv = rl_canvas.Canvas(buf, pagesize=letter)
    w, h = letter
    for page_no in (1, 2):
        canv.setFont("Helvetica-Bold", 18)
        canv.drawCentredString(w / 2.0, h - 72, f"{title} - Page {page_no}")
        canv.setFont("Helvetica", 11)
        y = h - 125
        for line in range(1, 12):
            canv.drawString(
                64, y, f"Page {page_no} paragraph {line}: mobile layout verification text."
            )
            y -= 24
        canv.showPage()
    canv.save()
    return buf.getvalue()


WAIT_HELPER_JS = """
const waitFor = (fn, label, ms = 20000) =>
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
const rectOf = (el) => {
    const r = el.getBoundingClientRect();
    return { left: r.left, right: r.right, top: r.top, bottom: r.bottom, width: r.width, height: r.height };
};
const openTemplateCard = async (title) => {
    const card = await waitFor(
        () =>
            Array.from(document.querySelectorAll(".o_kanban_record:not(.o_kanban_ghost)")).find(
                (c) => c.textContent.includes(title)
            ),
        "template card"
    );
    card.querySelector(".o_sign_tpl_identity a").click();
};
"""


@tagged("post_install", "-at_install")
class TestSignMobileUI(HttpCase):
    """Issue #3 Sign mobile layout at 390x844 (LTR and real Arabic RTL)."""

    browser_size = "390x844"

    def _rtl_user(self):
        """Dedicated Arabic user (never touch the admin user's language)."""
        self.env["res.lang"]._activate_lang("ar_001")
        admin = self.env.ref("base.user_admin")
        return self.env["res.users"].create(
            {
                "name": "Sign Mobile RTL",
                "login": "sign_mobile_rtl_ui",
                "password": "sign_mobile_rtl_ui",
                "email": "sign.mobile.rtl@example.test",
                "lang": "ar_001",
                "group_ids": [(6, 0, admin.group_ids.ids)],
            }
        )

    def _seed_mobile_fixtures(self, owner):
        """Two-page template owned by the given user and favorited by them."""
        pdf_b64 = base64.b64encode(generate_two_page_contract_pdf()).decode("ascii")
        role = self.env["sign.item.role"].create(
            {"name": "Mobile Signer", "change_authorized": True}
        )
        res = (
            self.env["sign.template"]
            .with_user(owner)
            .create_from_attachment_data(
                [{"name": "Mobile Contract.pdf", "datas": pdf_b64}],
                active=True,
                name="Mobile Contract",
            )
        )
        tpl = self.env["sign.template"].browse(res["id"])
        doc = tpl.document_ids[0]
        self.env["sign.item"].create(
            {
                "document_id": doc.id,
                "type_id": self.env.ref("sign.sign_item_type_signature").id,
                "responsible_id": role.id,
                "page": 1,
                "posX": 0.12,
                "posY": 0.45,
                "width": 0.28,
                "height": 0.07,
                "name": "Signature",
            }
        )
        tpl.favorited_ids = [(4, owner.id)]
        return tpl
    def _assert_kanban_mobile_js(self, expected_title):
        """JS assertions for C1 (kanban stack) and C4 (no horizontal overflow)."""
        js = """
        (async () => {
            __WAIT_HELPER__
            const expectedTitle = __EXPECTED_TITLE__;
            const card = await waitFor(() => {
                const cards = Array.from(document.querySelectorAll(".o_kanban_record:not(.o_kanban_ghost)"));
                return cards.find((c) => c.textContent.includes(expectedTitle));
            }, "template card");
            const row = card.querySelector(".o_sign_tpl_row");
            if (!row) throw new Error("Missing .o_sign_tpl_row");

            // C1: identity block is full-width and the title stays on one line.
            const identity = row.querySelector(".o_sign_tpl_identity");
            const titleLink = identity.querySelector("a");
            const rowRect = rectOf(row);
            const idRect = rectOf(identity);
            const titleRect = rectOf(titleLink);
            if (idRect.width < rowRect.width * 0.8) {
                throw new Error("Identity block is squeezed: " + JSON.stringify({idRect, rowRect}));
            }
            if (titleRect.height > 30) {
                throw new Error("Template title wraps vertically (single-letter column): " + JSON.stringify(titleRect));
            }
            const titleText = titleLink.innerText.trim();
            if (!titleText.includes(expectedTitle)) {
                throw new Error("Title text missing: " + titleText);
            }

            // C1: action buttons sit on their own line below the identity block, all visible.
            const actions = row.querySelector(".o_sign_tpl_actions");
            const actionsRect = rectOf(actions);
            const actionButtons = Array.from(actions.querySelectorAll("button"));
            if (actionButtons.length < 2) {
                throw new Error("Expected Send/Sign Now buttons on the card");
            }
            for (const label of ["Send", "Sign Now"]) {
                if (!actionButtons.some((b) => b.textContent.trim() === label)) {
                    throw new Error("Missing action button: " + label);
                }
            }
            if (actionsRect.top < idRect.bottom - 1) {
                throw new Error("Actions overlap identity: " + JSON.stringify({actionsRect, idRect}));
            }
            for (const btn of actionButtons) {
                const r = rectOf(btn);
                if (r.width <= 0 || r.height <= 0) {
                    throw new Error("Hidden action button: " + btn.textContent.trim());
                }
                if (r.left < rowRect.left - 1 || r.right > rowRect.right + 1) {
                    throw new Error("Action button overflows the row: " + JSON.stringify({label: btn.textContent.trim(), r, rowRect}));
                }
            }

            // C1: star and record menu are visible and inside the card.
            const star = identity.querySelector(".o_field_widget");
            const menu = card.querySelector(".o_dropdown_kanban");
            if (!star || !menu) throw new Error("Missing favorite star or kanban menu");
            const starRect = rectOf(star);
            const menuRect = rectOf(menu);
            const menuStyle = getComputedStyle(menu);
            if (menuStyle.visibility === "hidden" || menuStyle.display === "none") {
                throw new Error("Kanban record menu is not visible: " + menuStyle.visibility);
            }
            if (starRect.width <= 0 || starRect.height <= 0 || menuRect.width <= 0 || menuRect.height <= 0) {
                throw new Error("Star/menu has zero size: " + JSON.stringify({starRect, menuRect}));
            }
            const cardRect = rectOf(card);
            for (const [name, r] of [["star", starRect], ["menu", menuRect]]) {
                if (r.left < cardRect.left - 1 || r.right > cardRect.right + 1) {
                    throw new Error(name + " overflows the card: " + JSON.stringify({r, cardRect}));
                }
            }

            // C4: no horizontal page overflow on the Templates page.
            if (document.documentElement.scrollWidth > window.innerWidth + 1) {
                throw new Error("Horizontal overflow on Templates: " + document.documentElement.scrollWidth + " > " + window.innerWidth);
            }
            console.log("test successful");
        })().catch((err) => {
            console.error(err);
            throw err;
        });
        """
        return js.replace("__WAIT_HELPER__", WAIT_HELPER_JS).replace(
            "__EXPECTED_TITLE__", repr(expected_title)
        )

    def _assert_editor_mobile_js(self, expected_title, is_rtl):
        """JS assertions for C2/C3/C4; opens the editor from the kanban card."""
        js = """
        (async () => {
            __WAIT_HELPER__
            const expectedTitle = __EXPECTED_TITLE__;
            const isRtl = __IS_RTL__;
            await openTemplateCard(expectedTitle);
            await waitFor(() => document.querySelector(".o_sign_editor_shell"), "Template Editor");
            await waitForPaintedPdfCanvas("Painted Editor PDF.js canvas");

            // C2: mobile back/breadcrumb visible, with parent Templates + title.
            const back = await waitFor(() => {
                const el = document.querySelector(".o_sign_mobile_back");
                return el && el.getBoundingClientRect().width > 0 ? el : null;
            }, "mobile back breadcrumb");
            const backStyle = getComputedStyle(back);
            if (backStyle.display === "none" || backStyle.visibility === "hidden") {
                throw new Error("Mobile back control is hidden");
            }
            const backRect = rectOf(back);
            if (backRect.right > window.innerWidth + 1 || backRect.left < -1) {
                throw new Error("Mobile back control overflows the viewport: " + JSON.stringify(backRect));
            }
            const backText = back.innerText.replace(/\\s+/g, " ").trim();
            const parentText = (back.querySelector(".o_sign_mobile_back_parent") || back).innerText.trim();
            // In a real Arabic (RTL) bundle the hard-coded "Templates" label is translated.
            const parentLabels = ["Templates", "\u0627\u0644\u0642\u0648\u0627\u0644\u0628"];
            if (!parentLabels.includes(parentText) || !backText.includes(expectedTitle)) {
                throw new Error("Mobile breadcrumb text missing: " + backText + " parent=" + parentText);
            }
            // RTL-aware arrow: mirrored only under RTL.
            const icon = back.querySelector(".o_sign_mobile_back_icon");
            if (!icon) throw new Error("Missing mobile back arrow icon");
            const iconTransform = getComputedStyle(icon).transform;
            const mirrored = iconTransform.startsWith("matrix(-1");
            if (isRtl && !mirrored) {
                throw new Error("Back arrow is not mirrored under RTL: " + iconTransform);
            }
            if (!isRtl && mirrored) {
                throw new Error("Back arrow is mirrored under LTR: " + iconTransform);
            }

            // C2: mobile Send split + cog usable, no topbar overflow.
            const controlBar = document.querySelector(".o_sign_control_bar");
            const barRect = rectOf(controlBar);
            if (barRect.right > window.innerWidth + 1) {
                throw new Error("Control bar overflows viewport: " + JSON.stringify(barRect));
            }
            const splitGroup = controlBar.querySelector(".btn-group");
            const cog = controlBar.querySelector(".o_sign_cb_breadcrumb button");
            if (!splitGroup || !cog) throw new Error("Missing mobile Send split or cog");
            for (const [name, el] of [["send-split", splitGroup], ["cog", cog]]) {
                const r = rectOf(el);
                if (r.width <= 0 || r.height <= 0 || r.right > window.innerWidth + 1 || r.left < -1) {
                    throw new Error(name + " is not usable inside the viewport: " + JSON.stringify(r));
                }
            }
            if (barRect.height > 64) {
                throw new Error("Control bar grew/wrapped on mobile: " + barRect.height);
            }

            // C3: PDF pages are centered within the scroll area's usable (client)
            // width and fit it (classic vertical scrollbars occupy the outer edge).
            const scroller = document.querySelector(".o_sign_pdf_scroll_area");
            const outerRect = scroller.getBoundingClientRect();
            const scrollerRect = {
                left: outerRect.left + scroller.clientLeft,
                right: outerRect.left + scroller.clientLeft + scroller.clientWidth,
            };
            const pages = Array.from(document.querySelectorAll(".o_sign_pdf_page_wrap"));
            if (pages.length < 2) {
                throw new Error("Expected a 2-page PDF, found " + pages.length + " pages");
            }
            if (scroller.scrollWidth > scroller.clientWidth + 1) {
                throw new Error("PDF scroller has horizontal scroll: " + scroller.scrollWidth + " > " + scroller.clientWidth);
            }
            for (const pageEl of pages) {
                const pr = rectOf(pageEl);
                if (pr.left < scrollerRect.left - 1 || pr.right > scrollerRect.right + 1) {
                    throw new Error("PDF page is clipped horizontally: " + JSON.stringify({pr, scrollerRect}));
                }
                const leftGap = pr.left - scrollerRect.left;
                const rightGap = scrollerRect.right - pr.right;
                if (Math.abs(leftGap - rightGap) > 2) {
                    throw new Error("PDF page is not centered: leftGap=" + leftGap + " rightGap=" + rightGap);
                }
            }

            // C3: the complete last page is reachable above the collapsed mobile sheet.
            scroller.scrollTop = scroller.scrollHeight;
            await new Promise((r) => setTimeout(r, 400));
            const sheet = document.querySelector(".o_sign_mobile_sheet");
            const lastPage = pages[pages.length - 1];
            const lastRect = rectOf(lastPage);
            const sheetRect = rectOf(sheet);
            if (lastRect.bottom > sheetRect.top + 1) {
                throw new Error("Last PDF page is cut/covered by the mobile sheet: pageBottom=" + lastRect.bottom + " sheetTop=" + sheetRect.top);
            }
            if (lastRect.top < scrollerRect.top - 1) {
                throw new Error("Last PDF page starts above the scroll viewport at max scroll");
            }

            // C4: no horizontal page overflow.
            if (document.documentElement.scrollWidth > window.innerWidth + 1) {
                throw new Error("Horizontal overflow on Template Editor: " + document.documentElement.scrollWidth + " > " + window.innerWidth);
            }

            // C2: the mobile back control really navigates to Templates (onBackToTemplates).
            back.click();
            await waitFor(
                () => document.querySelector(".o_sign_tpl_row") || document.querySelector(".o_sign_template_kanban"),
                "Templates list after mobile back"
            );
            console.log("test successful");
        })().catch((err) => {
            console.error(err);
            throw err;
        });
        """
        return (
            js.replace("__WAIT_HELPER__", WAIT_HELPER_JS)
            .replace("__EXPECTED_TITLE__", repr(expected_title))
            .replace("__IS_RTL__", "true" if is_rtl else "false")
        )

    def test_chrome_mobile_ltr_templates_and_editor(self):
        """390x844 LTR: C1 kanban stack + C2/C3 editor breadcrumb and PDF fit."""
        admin = self.env.ref("base.user_admin")
        tpl = self._seed_mobile_fixtures(admin)
        act_tpl = self.env.ref("sign.sign_template_action")
        self.browser_js(
            f"/odoo/action-{act_tpl.id}",
            self._assert_kanban_mobile_js("Mobile Contract"),
            login="admin",
            timeout=90,
        )
        self.browser_js(
            f"/odoo/action-{act_tpl.id}",
            self._assert_editor_mobile_js("Mobile Contract", is_rtl=False),
            login="admin",
            timeout=120,
        )
        self.assertTrue(tpl.exists())

    def test_chrome_mobile_rtl_templates_and_editor(self):
        """390x844 real Arabic RTL: C1 + C2 (mirrored arrow) + C3 parity."""
        rtl_user = self._rtl_user()
        tpl = self._seed_mobile_fixtures(rtl_user)
        act_tpl = self.env.ref("sign.sign_template_action")
        js_rtl_check = """
        (async () => {
            const waitFor = (fn, label, ms = 15000) =>
                new Promise((resolve, reject) => {
                    const start = Date.now();
                    const tick = () => {
                        const res = fn();
                        if (res) return resolve(res);
                        if (Date.now() - start > ms) return reject(new Error("Timeout: " + label));
                        setTimeout(tick, 120);
                    };
                    tick();
                });
            await waitFor(
                () => document.body.classList.contains("o_rtl") || document.documentElement.dir === "rtl",
                "RTL bundle"
            );
            if (!document.body.classList.contains("o_rtl")) {
                throw new Error("RTL bundle not active: body classes=" + document.body.className);
            }
            console.log("test successful");
        })().catch((err) => { console.error(err); throw err; });
        """
        self.browser_js(
            f"/odoo/action-{act_tpl.id}", js_rtl_check, login=rtl_user.login, timeout=60
        )
        self.browser_js(
            f"/odoo/action-{act_tpl.id}",
            self._assert_kanban_mobile_js("Mobile Contract"),
            login=rtl_user.login,
            timeout=90,
        )
        self.browser_js(
            f"/odoo/action-{act_tpl.id}",
            self._assert_editor_mobile_js("Mobile Contract", is_rtl=True),
            login=rtl_user.login,
            timeout=120,
        )
        self.assertTrue(tpl.exists())
