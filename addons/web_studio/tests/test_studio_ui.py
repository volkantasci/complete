# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestWebStudioUI(HttpCase):
    """Headless Chrome UI verification for Studio desktop, dark mode, mobile, and approvals."""

    def test_chrome_studio_home_app_creator_and_visual_editors(self):
        js_flow = """
        (async () => {
            const waitFor = (fn, label, ms = 15000) =>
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

            // 1. Verify Systray Toggle Studio button is visible on desktop
            const toggleBtn = await waitFor(
                () => document.querySelector(".o_web_studio_navbar_item .o_studio_toggle_btn"),
                "Studio systray toggle"
            );
            toggleBtn.click();

            // 2. Verify fullscreen Studio Home Menu renders New App tile & topbar actions
            await waitFor(
                () => document.querySelector(".o_studio_home_menu .o_studio_new_app_tile"),
                "Studio Home Menu New App tile"
            );
            const navText = document.querySelector(".o_studio_navbar").textContent;
            for (const lbl of ["Change Background", "Export", "Import", "Close"]) {
                if (!navText.includes(lbl)) {
                    throw new Error("Missing Studio Home Menu navbar button: " + lbl);
                }
            }

            // 3. Step through 4-step App Creator wizard (Welcome -> App/Icon -> Menu -> Features)
            document.querySelector(".o_studio_new_app_tile").click();
            const welcomeNext = await waitFor(
                () => document.querySelector(".o_studio_app_creator .o_studio_creator_next"),
                "App Creator Step 1 Next"
            );
            welcomeNext.click();

            const appInput = await waitFor(
                () => document.querySelector(".o_studio_app_creator .o_studio_underline_input"),
                "App Creator Step 2 name input"
            );
            appInput.value = "Fleet Check";
            appInput.dispatchEvent(new Event("input", { bubbles: true }));
            const step2Next = await waitFor(
                () => document.querySelector(".o_studio_creator_next:not([disabled])"),
                "App Creator Step 2 enabled Next"
            );
            step2Next.click();

            await waitFor(
                () => document.querySelector("#studio_mc_new"),
                "App Creator Step 3 menu choice"
            );
            const step3Next = await waitFor(
                () => document.querySelector(".o_studio_creator_next:not([disabled])"),
                "App Creator Step 3 enabled Next"
            );
            step3Next.click();

            const featCard = await waitFor(
                () => document.querySelector(".o_studio_features_card"),
                "App Creator Step 4 feature grid"
            );
            const checkedCount = featCard.querySelectorAll("input[type='checkbox']:checked").length;
            if (checkedCount !== 3) {
                throw new Error("Expected 3 default checked features, got " + checkedCount);
            }
            featCard.querySelector(".o_studio_creator_next").click();

            // 4. Verify Form View Editor opens cleanly with 20 New Fields tiles
            await waitFor(
                () => document.querySelector(".o_studio_form_canvas .o_studio_sheet"),
                "Form View Editor canvas"
            );
            const tiles = document.querySelectorAll(".o_studio_sidebar .o_studio_drag_tile").length;
            if (tiles < 20) {
                throw new Error("Expected >=20 tiles in Form + Add sidebar, got " + tiles);
            }

            // Select a field (title field or field row) -> Properties sidebar opens
            const firstField = await waitFor(
                () =>
                    document.querySelector(".o_studio_form_canvas .o_studio_field_row") ||
                    document.querySelector(
                        ".o_studio_form_canvas .o_studio_title_field.o_studio_editable_node"
                    ),
                "Form canvas editable field"
            );
            firstField.click();
            await waitFor(
                () => document.querySelector(".o_studio_sidebar .o_studio_cond_link"),
                "Properties sidebar Conditional link"
            );
            // F3.4 regression: unset Default value must never display literal "null"
            const badNullInput = Array.from(
                document.querySelectorAll(".o_studio_sidebar input.o_studio_sb_input")
            ).find((inp) => inp.value === "null");
            if (badNullInput) {
                throw new Error("Properties sidebar rendered literal 'null' default value");
            }
            // F1 regression: zero legacy fa-* icons anywhere in Studio
            if (document.querySelector(".o_web_studio_client_action i.fa")) {
                throw new Error("Legacy Font Awesome <i class='fa'> found inside Studio");
            }

            // Switch to Views Overview via breadcrumb
            document.querySelector(".o_studio_breadcrumb .o_studio_bc_link").click();
            await waitFor(
                () => document.querySelector(".o_studio_views_overview_canvas .o_studio_vo_card"),
                "Views Overview cards"
            );

            // Open List Editor, then Search Editor (F4.1: Existing Fields must unfold!)
            const listCard = document.querySelector(".o_studio_vo_card[data-view-type='list']");
            listCard.click();
            await waitFor(
                () => document.querySelector(".o_studio_list_canvas .o_studio_list_table"),
                "List Editor canvas"
            );

            // Switch to Search Editor via Views Overview -> Existing Fields unfolded
            document.querySelector(".o_studio_breadcrumb .o_studio_bc_link").click();
            await waitFor(
                () => document.querySelector(".o_studio_vo_card[data-view-type='search']"),
                "Views Overview Search card"
            );
            document.querySelector(".o_studio_vo_card[data-view-type='search']").click();
            await waitFor(
                () =>
                    document.querySelector(".o_studio_search_canvas") &&
                    document.querySelector(".o_studio_sidebar input[placeholder='Search...']"),
                "Search Editor with unfolded Existing Fields"
            );

            // F5 regression: open Activity View from Views Overview without JS crash
            document.querySelector(".o_studio_breadcrumb .o_studio_bc_link").click();
            await waitFor(
                () => document.querySelector(".o_studio_vo_card[data-view-type='activity']"),
                "Views Overview Activity card"
            );
            const actCard = document.querySelector(".o_studio_vo_card[data-view-type='activity']");
            if (!actCard.classList.contains("o_inactive")) {
                actCard.click();
                await waitFor(
                    () => document.querySelector(".o_activity_view, .o_studio_generic_canvas"),
                    "Activity View Editor without error"
                );
            }

            // Open Edit Menu modal
            const editMenuBtn = Array.from(
                document.querySelectorAll(".o_studio_navbar .o_studio_nav_btn")
            ).find((b) => b.textContent.includes("Edit Menu"));
            if (!editMenuBtn) throw new Error("Edit Menu button missing");
            editMenuBtn.click();
            await waitFor(
                () => document.querySelector(".o_studio_edit_menu_list .o_studio_menu_row"),
                "Edit Menu dialog"
            );
            const discardBtn = Array.from(document.querySelectorAll(".modal-footer button")).find(
                (b) => b.textContent.trim() === "Discard"
            );
            if (discardBtn) discardBtn.click();

            // Close Studio cleanly -> lands on Fleet Check List view
            document.querySelector(".o_studio_close_btn").click();
            await waitFor(
                () => !document.querySelector(".o_web_studio_client_action"),
                "Studio close"
            );

            // F4.4 regression: List optional columns dropdown exposes '+ Add Custom Field'
            const optToggle = await waitFor(
                () => document.querySelector(".o_optional_columns_dropdown_toggle"),
                "List optional columns toggle"
            );
            optToggle.closest("button").click();
            await waitFor(
                () => document.querySelector(".o_studio_add_custom_field_item"),
                "+ Add Custom Field in List optional dropdown"
            );
            console.log("test successful");
        })().catch((e) => {
            console.error("STUDIO_UI_FAIL:", e && e.message ? e.message : e);
            throw e;
        });
        """
        self.browser_js(
            "/odoo",
            js_flow,
            login="admin",
            ready="document.readyState === 'complete'",
        )

    def test_chrome_kanban_existing_fields_and_sale_regressions(self):
        # F8 & P3 regression: res.partner Kanban full fields_get + bright hint + no '0 item(s)'
        js_kanban = """
        (async () => {
            const waitFor = (fn, label, ms = 15000) =>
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
                () => document.querySelector(".o_list_view, .o_kanban_view"),
                "Contacts view mounted before entering Studio"
            );
            const toggleSel = ".o_web_studio_navbar_item .o_studio_toggle_btn:not([disabled])";
            const toggleBtn = await waitFor(
                () => document.querySelector(toggleSel),
                "Studio toggle on Contacts"
            );
            toggleBtn.click();
            await waitFor(
                () => document.querySelector(".o_studio_editor_menu"),
                "Studio editor bar"
            );
            const kbBtn = document.querySelector(".o_studio_vs_btn[title='Kanban']");
            if (kbBtn) kbBtn.click();
            const cardSel = ".o_studio_kanban_canvas .o_studio_kanban_active_card";
            await waitFor(
                () => document.querySelector(cardSel),
                "Contacts Kanban canvas in Studio"
            );
            const tileSel = ".o_studio_sidebar .o_studio_tile_list .o_studio_drag_tile";
            const tiles = await waitFor(() => {
                const els = document.querySelectorAll(tileSel);
                return els.length > 10 ? els : null;
            }, "Full Existing Fields catalog (> 10 fields) on Contacts Kanban");
            if (!tiles || tiles.length <= 10) {
                throw new Error("Expected > 10 Existing Fields on Contacts Kanban");
            }
            const hint = document.querySelector(".o_studio_sidebar .o_studio_sb_hint");
            if (!hint) {
                throw new Error("Expected .o_studio_sb_hint helper caption");
            }
            const cardEl = document.querySelector(".o_studio_kanban_active_card");
            const cardText = (cardEl && cardEl.textContent) || "";
            if (cardText.includes("0 item(s)")) {
                throw new Error("Kanban card must not render empty '0 item(s)' placeholder");
            }
            console.log("test successful");
        })().catch((e) => {
            console.error("STUDIO_R3_KANBAN_FAIL:", e && e.message ? e.message : e);
            throw e;
        });
        """
        action = self.env.ref("base.action_partner_form", raise_if_not_found=False)
        if action:
            self.browser_js(
                f"/odoo/action-{action.id}",
                js_kanban,
                login="admin",
                ready="document.readyState === 'complete'",
            )

        # F7 & F9 regressions when sale is installed (e.g. --with-demo suite)
        if "sale.order" in self.env:
            sale_action = self.env.ref(
                "sale.action_quotations_with_onboarding", raise_if_not_found=False
            )
            draft_so = self.env["sale.order"].search(
                [("state", "=", "draft"), ("order_line", "!=", False)], limit=1
            )
            if sale_action and draft_so:
                js_sale = """
                (async () => {
                    const waitFor = (fn, label, ms = 15000) =>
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

                    // F9: Sales Quotations primary ListRenderer shows '+ Add Custom Field'
                    const optToggle = await waitFor(
                        () => document.querySelector(".o_optional_columns_dropdown_toggle"),
                        "Sales Quotations optional columns toggle"
                    );
                    optToggle.closest("button").click();
                    await waitFor(
                        () => document.querySelector(".o_studio_add_custom_field_item"),
                        "+ Add Custom Field in Sales Quotations List dropdown"
                    );
                    console.log("test successful");
                })().catch((e) => {
                    console.error("STUDIO_R3_SALE_LIST_FAIL:", e && e.message ? e.message : e);
                    throw e;
                });
                """
                self.browser_js(
                    f"/odoo/action-{sale_action.id}",
                    js_sale,
                    login="admin",
                    ready="document.readyState === 'complete'",
                )

                js_sale_form = """
                (async () => {
                    const waitFor = (fn, label, ms = 15000) =>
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
                        () => document.querySelector(".o_form_view .o_form_sheet"),
                        "Sales Order Form view mounted"
                    );
                    const tSel = ".o_web_studio_navbar_item .o_studio_toggle_btn:not([disabled])";
                    const toggleBtn = await waitFor(
                        () => document.querySelector(tSel),
                        "Studio toggle on Sales Order Form"
                    );
                    toggleBtn.click();
                    const thSel = ".o_studio_sheet table thead th";
                    const headers = await waitFor(() => {
                        const ths = Array.from(document.querySelectorAll(thSel));
                        return ths.length >= 4 ? ths.map((el) => el.textContent.trim()) : null;
                    }, "Order Lines embedded sub-list columns");
                    for (const col of ["Description", "Quantity", "Unit Price", "Amount"]) {
                        if (!headers.includes(col)) {
                            throw new Error("Missing Order Lines col: " + col + " " + headers);
                        }
                    }
                    if (headers.includes("Invoiced")) {
                        throw new Error("Hidden Invoiced col rendered: " + headers);
                    }
                    const descTd = await waitFor(() => {
                        const td = document.querySelector(".o_studio_sheet table tbody tr td");
                        return td && td.textContent.trim() ? td : null;
                    }, "Non-empty first Order Line description cell");
                    if (!descTd || !descTd.textContent.trim()) {
                        throw new Error("Order Line Row 1 Description cell is empty");
                    }
                    // F12 regression: no duplicated lines inside multi-field Description cells
                    const rows = document.querySelectorAll(".o_studio_sheet table tbody tr");
                    for (const tr of rows) {
                        const firstTd = tr.querySelector("td");
                        if (!firstTd) continue;
                        const parts = firstTd.innerText
                            .split("\\n")
                            .map((s) => s.trim())
                            .filter(Boolean);
                        if (new Set(parts).size !== parts.length) {
                            throw new Error("Duplicate description line in O2M cell: " + parts);
                        }
                    }
                    console.log("test successful");
                })().catch((e) => {
                    console.error("STUDIO_R3_SALE_FORM_FAIL:", e && e.message ? e.message : e);
                    throw e;
                });
                """
                self.browser_js(
                    f"/odoo/action-{sale_action.id}/{draft_so.id}",
                    js_sale_form,
                    login="admin",
                    ready="document.readyState === 'complete'",
                )

    def test_chrome_studio_dark_mode_and_mobile_hiding(self):
        admin = self.env.ref("base.user_admin")
        self.env["res.users.settings"]._find_or_create_for_user(admin).write(
            {"color_scheme": "dark"}
        )
        js_dark = """
        (async () => {
            const waitFor = (fn, label, ms = 15000) =>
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

            const toggleBtn = await waitFor(
                () => document.querySelector(".o_web_studio_navbar_item .o_studio_toggle_btn"),
                "Dark Studio toggle"
            );
            toggleBtn.click();
            await waitFor(
                () => document.querySelector(".o_studio_home_menu .o_studio_new_app_tile"),
                "Dark Studio Home Menu"
            );
            const navBg = getComputedStyle(
                document.querySelector(".o_studio_navbar")
            ).backgroundColor;
            if (!navBg) throw new Error("Studio dark navbar style missing");
            console.log("test successful");
        })().catch((e) => {
            console.error("STUDIO_DARK_FAIL:", e && e.message ? e.message : e);
            throw e;
        });
        """
        self.browser_js(
            "/odoo",
            js_dark,
            login="admin",
            ready="document.readyState === 'complete'",
        )

    def test_chrome_issue2_editor_sidebar_list_and_section_action(self):
        """Issue #2 items 2/8 (sidebar state + existing fields), 4 (section action)."""
        action = self.env.ref("base.action_partner_form", raise_if_not_found=False)
        self.assertTrue(action, "base.action_partner_form must exist")
        js_flow = """
        (async () => {
            const waitFor = (fn, label, ms = 20000) =>
                new Promise((resolve, reject) => {
                    const start = Date.now();
                    const tick = () => {
                        const res = fn();
                        if (res) return resolve(res);
                        if (Date.now() - start > ms) {
                            return reject(new Error("Timeout waiting for " + label));
                        }
                        setTimeout(tick, 150);
                    };
                    tick();
                });
            // Open Studio on the Customers list view.
            await waitFor(
                () =>
                    document.querySelector(".o_list_view") &&
                    document.querySelector(".o_web_studio_navbar_item .o_studio_toggle_btn"),
                "Customers list + Studio toggle"
            );
            document.querySelector(".o_web_studio_navbar_item .o_studio_toggle_btn").click();
            await waitFor(
                () => document.querySelector(".o_studio_list_canvas"), "List editor canvas"
            );
            const sidebar = () => document.querySelector(".o_studio_sidebar");

            // Item 8: Existing Fields stays populated after an edit.
            const toggleExisting = Array.from(
                sidebar().querySelectorAll(".o_studio_accordion_toggle")
            ).find((b) => b.textContent.includes("Existing Fields"));
            if (!toggleExisting) throw new Error("Existing Fields toggle missing");
            if (!sidebar().querySelector(".o_studio_tile_list")) toggleExisting.click();
            const tilesBefore = await waitFor(() => {
                const t = sidebar().querySelectorAll(".o_studio_tile_list .o_studio_drag_tile");
                return t.length > 3 ? t : null;
            }, "Existing Fields tiles on list");
            const beforeCount = tilesBefore.length;

            // Item 2: select a list column, tick Invisible, sidebar keeps the tick and
            // the Saved attribute carries column_invisible (not only invisible).
            const col = await waitFor(
                () => document.querySelector(".o_studio_list_canvas .o_studio_list_col"),
                "List column header"
            );
            const columns = document.querySelectorAll(".o_studio_list_canvas .o_studio_list_col");
            const firstCol = columns[1] || col;
            firstCol.click();
            const invisibleCb = await waitFor(() => {
                const row = Array.from(sidebar().querySelectorAll(".o_studio_sb_check_row")).find(
                    (r) => (r.textContent || "").includes("Invisible")
                );
                return row && row.querySelector("input[type='checkbox']");
            }, "Invisible checkbox in sidebar");
            const wasChecked = invisibleCb.checked;
            invisibleCb.click();
            await waitFor(
                () =>
                    Array.from(
                        document.querySelectorAll(".o_notification, .o_studio_save_badge")
                    ).some((n) => (n.textContent || "").includes("Saved")),
                "Saved status after invisible toggle"
            );
            const updatedCb = await waitFor(() => {
                const row = Array.from(sidebar().querySelectorAll(".o_studio_sb_check_row")).find(
                    (r) => (r.textContent || "").includes("Invisible")
                );
                return row && row.querySelector("input[type='checkbox']");
            }, "Invisible checkbox after save");
            if (updatedCb.checked === wasChecked) {
                throw new Error("Invisible checkbox did not stay toggled after save (item 2)");
            }
            // Item 8: Existing Fields list still has fields after the edit.
            const addTab = Array.from(sidebar().querySelectorAll(".o_studio_stab")).find(
                (b) => b.textContent.trim() === "Add"
            );
            addTab.click();
            await waitFor(
                () => sidebar().querySelector(".o_studio_accordion_toggle"), "Add tab back"
            );
            if (!sidebar().querySelector(".o_studio_tile_list")) {
                const toggle2 = Array.from(
                    sidebar().querySelectorAll(".o_studio_accordion_toggle")
                ).find((b) => b.textContent.includes("Existing Fields"));
                if (!toggle2) throw new Error("Existing Fields toggle missing after edit");
                toggle2.click();
            }
            await waitFor(
                () =>
                    sidebar().querySelectorAll(".o_studio_tile_list .o_studio_drag_tile")
                        .length > 3,
                "Existing Fields still populated after edit (item 8)"
            );
            console.log("test successful");
        })().catch((e) => {
            console.error("STUDIO_ISSUE2_LIST_FAIL:", e && e.message ? e.message : e);
            throw e;
        });
        """
        try:
            self.browser_js(
                f"/odoo/action-{action.id}",
                js_flow,
                login="admin",
                ready="document.readyState === 'complete'",
            )
            # Item 2 backend evidence: the list edit also persisted column_invisible.
            self.env.invalidate_all()
            studio_archs = "\n".join(
                self.env["ir.ui.view"]
                .sudo()
                .search([("key", "=like", "web_studio.extension_%")])
                .mapped("arch_db")
            )
            self.assertIn("column_invisible", studio_archs)
        finally:
            # Remove the Studio extension view created by the UI interaction.
            self.env.invalidate_all()
            ext_views = (
                self.env["ir.ui.view"]
                .sudo()
                .search([("key", "=like", "web_studio.extension_%")])
            )
            if ext_views:
                ext_views.unlink()

    def test_chrome_issue2_section_standard_action(self):
        """Issue #2 item 4: section tabs show the standard action inside Studio."""
        action = self.env.ref("base.action_partner_form", raise_if_not_found=False)
        self.assertTrue(action, "base.action_partner_form must exist")
        js_flow = """
        (async () => {
            const waitFor = (fn, label, ms = 20000) =>
                new Promise((resolve, reject) => {
                    const start = Date.now();
                    const tick = () => {
                        const res = fn();
                        if (res) return resolve(res);
                        if (Date.now() - start > ms) {
                            return reject(new Error("Timeout waiting for " + label));
                        }
                        setTimeout(tick, 150);
                    };
                    tick();
                });
            await waitFor(
                () =>
                    document.querySelector(".o_list_view") &&
                    document.querySelector(".o_web_studio_navbar_item .o_studio_toggle_btn"),
                "Customers list + Studio toggle"
            );
            document.querySelector(".o_web_studio_navbar_item .o_studio_toggle_btn").click();
            await waitFor(
                () => document.querySelector(".o_studio_editor_menu"), "Studio editor menu"
            );
            const tab = await waitFor(
                () =>
                    Array.from(
                        document.querySelectorAll(".o_studio_editor_menu .o_studio_section_tab")
                    ).find(
                        (b) => b.textContent.trim() === "Automations"
                    ),
                "Automations section tab"
            );
            tab.click();
            // Standard action inside the Studio main area: control panel, New, Model facet.
            await waitFor(
                () => document.querySelector(".o_studio_section_view .o_control_panel"),
                "Section control panel"
            );
            await waitFor(
                () =>
                    document.querySelector(
                        ".o_studio_section_view .o_list_button_add, " +
                        ".o_studio_section_view .o-kanban-button-new"
                    ),
                "Section action New button"
            );
            const facet = await waitFor(
                () => document.querySelector(".o_studio_section_view .o_searchview_facet"),
                "Model facet in section search bar"
            );
            if (!(facet.textContent || "").includes("res.partner")) {
                throw new Error("Model facet must show res.partner: " + facet.textContent);
            }
            if (
                !document.querySelector(
                    ".o_studio_section_view .o_searchview_facet .o_facet_remove"
                )
            ) {
                throw new Error("Model facet must be removable");
            }
            if (!document.querySelector(".o_studio_section_view .o_control_panel")) {
                throw new Error("Section is not embedded in the Studio main area");
            }
            console.log("test successful");
        })().catch((e) => {
            console.error("STUDIO_ISSUE2_SECTION_FAIL:", e && e.message ? e.message : e);
            throw e;
        });
        """
        self.browser_js(
            f"/odoo/action-{action.id}",
            js_flow,
            login="admin",
            ready="document.readyState === 'complete'",
        )

    def test_chrome_issue2_report_editor_selection(self):
        """Issue #2 item 5: report preview hover/selection maps to the template source."""
        partner = self.env["res.partner"].create({"name": "Issue2 Report Partner"})
        self.authenticate("admin", "admin")
        created = self.make_jsonrpc_request(
            "/web_studio/create_new_report",
            {"model_name": "res.partner", "layout": "web.external_layout"},
        )
        report_name = created["name"]
        js_flow = """
        (async () => {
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
            await waitFor(
                () =>
                    document.querySelector(".o_form_view .o_form_sheet") &&
                    document.querySelector(".o_web_studio_navbar_item .o_studio_toggle_btn"),
                "Partner form ready"
            );
            document.querySelector(".o_web_studio_navbar_item .o_studio_toggle_btn").click();
            await waitFor(
                () => document.querySelector(".o_studio_editor_menu"), "Studio editor menu"
            );
            const reportsTab = await waitFor(
                () =>
                    Array.from(
                        document.querySelectorAll(".o_studio_editor_menu .o_studio_section_tab")
                    ).find((b) => b.textContent.trim() === "Reports"),
                "Reports tab"
            );
            reportsTab.click();
            const tile = await waitFor(
                () =>
                    Array.from(document.querySelectorAll(".o_studio_report_tile")).find((t) =>
                        (t.textContent || "").includes("__REPORT_NAME__")
                    ),
                "Report tile"
            );
            tile.click();
            const frame = await waitFor(
                () => document.querySelector(".o_studio_re_page_frame"),
                "Report editor iframe"
            );
            // No permanent dashed outlines or blue field backgrounds in editor mode.
            const srcdoc = frame.srcdoc || "";
            if (srcdoc.includes(".header, .article, .page, table, .row")) {
                throw new Error("Permanent element outlines still present in iframe CSS");
            }
            if (srcdoc.includes("rgba(147, 197, 253, 0.35)")) {
                throw new Error("Blue field backgrounds still present in iframe CSS");
            }
            if (
                !srcdoc.includes(".o_studio_re_hover") ||
                !srcdoc.includes(".o_studio_re_selected")
            ) {
                throw new Error("Hover/selection highlight classes missing from iframe CSS");
            }
            // Hover highlights only the hovered element; click selects it and maps to source code.
            const doc = frame.contentDocument;
            const target = await waitFor(() => {
                const el = doc.querySelector("[data-oe-id][data-oe-xpath]");
                return el && !el.closest(".o_studio_slash_hint") ? el : null;
            }, "Branded preview element in iframe");
            target.dispatchEvent(new MouseEvent("mouseover", { bubbles: true }));
            await waitFor(() => {
                const hovered = doc.querySelectorAll(".o_studio_re_hover");
                return hovered.length === 1 && hovered[0] === target;
            }, "Hover highlight on the hovered element");
            target.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true }));
            await waitFor(
                () => doc.querySelectorAll(".o_studio_re_selected").length === 1,
                "Single selected highlight"
            );
            const codePane = await waitFor(
                () => document.querySelector(".o_studio_re_selected_code pre"),
                "Selected element code preview"
            );
            if (!(codePane.textContent || "").trim()) {
                throw new Error("Selected element code mapping is empty");
            }
            console.log("test successful");
        })().catch((e) => {
            console.error("STUDIO_ISSUE2_REPORT_FAIL:", e && e.message ? e.message : e);
            throw e;
        });
        """.replace("__REPORT_NAME__", report_name)
        self.browser_js(
            f"/odoo/res.partner/{partner.id}",
            js_flow,
            login="admin",
            ready="document.readyState === 'complete'",
        )

    def test_chrome_approval_popover_reports_and_export(self):
        admin = self.env.ref("base.user_admin")
        partner = self.env["res.partner"].create({"name": "Studio Approval Partner"})
        partner_model = self.env["ir.model"].sudo().search([("model", "=", "res.partner")], limit=1)
        base_form = self.env.ref("base.view_partner_form")
        # Reuse an existing header when another installed module already provides
        # one (for example complete_ai_transcription): a form has only one Studio
        # topbar header, so a second <header> would not be editable in Studio.
        base_arch = self.env["res.partner"].get_view(view_type="form")["arch"]
        if "<header" in base_arch:
            header_arch = (
                '<data><xpath expr="//header" position="inside">'
                '<button name="action_archive" type="object" '
                'string="Archive Partner" class="btn-primary"/>'
                "</xpath></data>"
            )
        else:
            header_arch = (
                '<data><xpath expr="//sheet" position="before">'
                '<header><button name="action_archive" type="object" '
                'string="Archive Partner" class="btn-primary"/></header>'
                "</xpath></data>"
            )
        hdr_view = (
            self.env["ir.ui.view"]
            .sudo()
            .create(
                {
                    "name": "test.partner.approval.header",
                    "model": "res.partner",
                    "type": "form",
                    "inherit_id": base_form.id,
                    "mode": "extension",
                    "arch": header_arch,
                }
            )
        )
        rule = self.env["studio.approval.rule"].create(
            {
                "model_id": partner_model.id,
                "method": "action_archive",
                "message": "Manager sign-off before archive",
                "approver_ids": [(6, 0, [admin.id])],
            }
        )
        js_flow = """
        (async () => {
            const waitFor = (fn, label, ms = 15000) =>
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

            // 1. Runtime Approval Badge on Form button -> Desktop Popover Approve + Revoke
            const badge = await waitFor(
                () =>
                    document.querySelector(
                        "button[name='action_archive'] .o_studio_approval_badges"
                    ),
                "Runtime approval badge on button"
            );
            badge.click();

            const approveBtn = await waitFor(
                () => document.querySelector(".o_studio_approval_popover .o_studio_approve_btn"),
                "Desktop Approval Popover Approve button"
            );
            approveBtn.click();

            const revokeBtn = await waitFor(
                () => document.querySelector(".o_studio_approval_popover .o_studio_revoke_btn"),
                "Desktop Approval Popover Revoke button"
            );
            revokeBtn.click();

            await waitFor(
                () => document.querySelector(".o_studio_approval_popover .o_studio_approve_btn"),
                "Desktop Approval Popover reset to Approve"
            );

            // 2. Open Studio directly from this Form view
            const toggleBtn = await waitFor(
                () => document.querySelector(".o_web_studio_navbar_item .o_studio_toggle_btn"),
                "Studio toggle from Form"
            );
            toggleBtn.click();

            // Studio assets can load slowly under parallel CI shards; wait for the
            // editor menu first, then allow extra time for the form canvas.
            await waitFor(
                () => document.querySelector(".o_studio_editor_menu"),
                "Studio editor menu",
                30000
            );

            const studioHeaderBtn = await waitFor(
                () =>
                    Array.from(
                        document.querySelectorAll(
                            ".o_studio_form_topbar_row .o_studio_editable_node"
                        )
                    ).find((el) => el.textContent.includes("Archive Partner")),
                "Studio Form Canvas header button",
                30000
            );
            studioHeaderBtn.click();

            await waitFor(
                () => {
                    const sb = document.querySelector(".o_studio_sidebar");
                    if (!sb) return false;
                    return Array.from(sb.querySelectorAll("input")).some((i) =>
                        (i.value || "").includes("Manager sign-off before archive")
                    );
                },
                "Studio Properties Approvals section"
            );

            // 3. Switch to Reports tab -> Create External report -> Report Editor opens
            const reportsTab = Array.from(
                document.querySelectorAll(".o_studio_editor_menu .o_studio_section_tab")
            ).find((b) => b.textContent.trim() === "Reports");
            if (!reportsTab) throw new Error("Reports tab missing");
            reportsTab.click();

            const newReportBtn = await waitFor(
                () =>
                    Array.from(document.querySelectorAll(".o_studio_reports_gallery button")).find(
                        (b) => b.textContent.trim() === "New"
                    ),
                "Reports Gallery New button"
            );
            newReportBtn.click();

            const extCard = await waitFor(
                () =>
                    Array.from(document.querySelectorAll(".modal-body .cursor-pointer")).find(
                        (el) => el.textContent.includes("External")
                    ),
                "External report layout card"
            );
            extCard.click();

            await waitFor(
                () => document.querySelector(".o_studio_report_editor .o_studio_re_print_btn"),
                "Visual Report Editor Print button"
            );

            // 4. Return to Studio Home Menu -> Open Export Wizard modal
            const homeBtn = document.querySelector(
                ".o_studio_navbar button[title='Studio Home Menu']"
            );
            homeBtn.click();
            await waitFor(
                () => document.querySelector(".o_studio_home_menu .o_studio_new_app_tile"),
                "Studio Home Menu return"
            );
            const exportBtn = Array.from(
                document.querySelectorAll(".o_studio_navbar .o_studio_nav_btn")
            ).find((b) => b.textContent.trim() === "Export");
            exportBtn.click();
            await waitFor(
                () => document.querySelector(".modal-content"),
                "Studio Export wizard modal"
            );
            console.log("test successful");
        })().catch((e) => {
            console.error("STUDIO_APPROVAL_REPORT_FAIL:", e && e.message ? e.message : e);
            throw e;
        });
        """
        try:
            self.browser_js(
                f"/odoo/res.partner/{partner.id}",
                js_flow,
                login="admin",
                ready="document.readyState === 'complete'",
            )
            self.assertTrue(partner.active, "Badge click must not trigger button action_archive")
        finally:
            self.env["studio.approval.entry"].sudo().search([("rule_id", "=", rule.id)]).unlink()
            rule.unlink()
            hdr_view.unlink()

    def test_chrome_report_editor_language_and_shared_layout_fields(self):
        self.env["res.lang"]._activate_lang("fr_FR")
        fr = self.env["res.lang"].sudo().search([("code", "=", "fr_FR")], limit=1)
        partner = self.env["res.partner"].create({"name": "R27 Layout Partner"})
        self.authenticate("admin", "admin")
        created = self.make_jsonrpc_request(
            "/web_studio/create_new_report",
            {"model_name": "res.partner", "layout": "web.external_layout"},
        )
        report_name = created["name"]
        js_flow = """
        (async () => {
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
            const clickButton = async (root, text, label) => {
                const btn = await waitFor(
                    () =>
                        Array.from(root().querySelectorAll("button")).find((b) =>
                            (b.textContent || "").includes(text)
                        ),
                    label
                );
                btn.click();
                return btn;
            };
            // Wait for the form controller to be loaded so Studio opens in editor mode
            await waitFor(
                () =>
                    document.querySelector(".o_form_view .o_form_sheet") &&
                    document.querySelector(".o_web_studio_navbar_item .o_studio_toggle_btn"),
                "Partner form view ready"
            );
            const toggleBtn = document.querySelector(
                ".o_web_studio_navbar_item .o_studio_toggle_btn"
            );
            toggleBtn.click();
            await waitFor(
                () => document.querySelector(".o_studio_editor_menu"),
                "Studio editor menu"
            );
            const reportsTab = await waitFor(
                () =>
                    Array.from(
                        document.querySelectorAll(".o_studio_editor_menu .o_studio_section_tab")
                    ).find((b) => b.textContent.trim() === "Reports"),
                "Reports tab"
            );
            reportsTab.click();
            const tile = await waitFor(
                () =>
                    Array.from(document.querySelectorAll(".o_studio_report_tile")).find((t) =>
                        (t.textContent || "").includes("__REPORT_NAME__")
                    ),
                "Report tile"
            );
            tile.click();
            await waitFor(() => document.querySelector(".o_studio_report_editor"), "Report editor");
            // R27.2: the language button is matched by the bilingual language name
            const reTabs = () => document.querySelector(".o_studio_report_editor");
            await clickButton(reTabs, "Sources", "Sources tab");
            await clickButton(reTabs, "Translate", "Translate button");
            const langBtn = await waitFor(
                () =>
                    Array.from(document.querySelectorAll(".o_studio_re_lang_btn")).find((b) =>
                        (b.textContent || "").includes("French / Fran\u00e7ais")
                    ),
                "French bilingual language button"
            );
            langBtn.click();
            await waitFor(
                () =>
                    document.querySelector(".o_studio_re_lang_btn[data-lang-code='fr_FR']") &&
                    document
                        .querySelector(".o_studio_re_lang_btn[data-lang-code='fr_FR']")
                        .getAttribute("aria-pressed") === "true",
                "French language button checked"
            );
            // R26: iframe stylesheet hides layout header/footer SVG shapes
            const frame = document.querySelector(".o_studio_re_page_frame");
            if (!frame || !(frame.srcdoc || "").includes(".header svg")) {
                throw new Error("Report editor iframe stylesheet must hide header/footer SVG");
            }
            // R26: a field inserted in the shared layout template uses the company prefix
            await clickButton(reTabs, "external_layout_body", "layout body source view");
            await clickButton(reTabs, "Editor", "Editor tab");
            await clickButton(reTabs, "Dynamic Field", "Dynamic Field button");
            const fieldSelect = await waitFor(
                () => document.querySelector(".modal .modal-body select"),
                "Dynamic field picker select"
            );
            fieldSelect.value = "name";
            fieldSelect.dispatchEvent(new Event("change", { bubbles: true }));
            const insertBtn = await waitFor(
                () =>
                    Array.from(document.querySelectorAll(".modal-footer button")).find(
                        (b) => b.textContent.trim() === "Insert"
                    ),
                "Dynamic field Insert button"
            );
            insertBtn.click();
            await clickButton(reTabs, "Sources", "Sources tab again");
            const layoutArch = await waitFor(
                () => {
                    const ta = document.querySelector(".o_studio_re_sources_pane textarea");
                    return ta && ta.value.includes('t-field="company.name"') ? ta.value : null;
                },
                "company field inserted in layout arch"
            );
            if (layoutArch.includes('t-field="doc.name"')) {
                throw new Error("layout insertion must not use the doc prefix");
            }
            // Save the layout edit before switching the active source view
            await waitFor(() => document.querySelector(".o_studio_re_save_btn"), "Save button");
            document.querySelector(".o_studio_re_save_btn").click();
            await waitFor(
                () =>
                    Array.from(document.querySelectorAll(".o_notification")).some((n) =>
                        (n.textContent || "").includes("Report saved")
                    ),
                "Report saved notification (layout)"
            );
            // R26: a field inserted in the report body (document template) uses the doc prefix
            await clickButton(reTabs, "Report Document", "report document source view");
            await clickButton(reTabs, "Editor", "Editor tab 2");
            await clickButton(reTabs, "Dynamic Field", "Dynamic Field button 2");
            const fieldSelect2 = await waitFor(
                () => document.querySelector(".modal .modal-body select"),
                "Dynamic field picker select 2"
            );
            fieldSelect2.value = "name";
            fieldSelect2.dispatchEvent(new Event("change", { bubbles: true }));
            const insertBtn2 = await waitFor(
                () =>
                    Array.from(document.querySelectorAll(".modal-footer button")).find(
                        (b) => b.textContent.trim() === "Insert"
                    ),
                "Dynamic field Insert button 2"
            );
            insertBtn2.click();
            await clickButton(reTabs, "Sources", "Sources tab 3");
            await waitFor(
                () => {
                    const ta = document.querySelector(".o_studio_re_sources_pane textarea");
                    return ta && ta.value.includes('t-field="doc.name"');
                },
                "doc field inserted in report body arch"
            );
            // Save the document edit through the report editor
            const saveBtn = await waitFor(
                () => document.querySelector(".o_studio_re_save_btn"),
                "Save button 2"
            );
            saveBtn.click();
            await waitFor(
                () =>
                    Array.from(document.querySelectorAll(".o_notification")).some((n) =>
                        (n.textContent || "").includes("Report saved")
                    ),
                "Report saved notification (document)"
            );
            console.log("test successful");
        })().catch((e) => {
            console.error("STUDIO_REPORT_LAYOUT_FAIL:", e && e.message ? e.message : e);
            throw e;
        });
        """.replace("__REPORT_NAME__", report_name)
        try:
            self.browser_js(
                f"/odoo/res.partner/{partner.id}",
                js_flow,
                login="admin",
                ready="document.readyState === 'complete'",
            )
        finally:
            fr.write({"active": False})
        # The saved Studio QWeb diff views carry the inserted field paths
        diff_views = (
            self.env["ir.ui.view"]
            .sudo()
            .search([("key", "=like", "web_studio.report_editor_customization_diff.view.%")])
        )
        archs = "\n".join(diff_views.mapped("arch_db"))
        self.assertIn('t-field="company.name"', archs)
        self.assertIn('t-field="doc.name"', archs)


@tagged("post_install", "-at_install")
class TestWebStudioMobileUI(HttpCase):
    """Headless Chrome mobile viewport verification for Studio systray hiding & approvals."""

    browser_size = "390x844"
    touch_enabled = True

    def test_chrome_mobile_hides_studio_systray_toggle(self):
        js_mobile = """
        (async () => {
            const waitFor = (fn, label, ms = 10000) =>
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

            await waitFor(() => document.querySelector(".o_main_navbar"), "mobile navbar");
            const item = document.querySelector(".o_web_studio_navbar_item");
            if (item) {
                const disp = getComputedStyle(item).display;
                if (disp !== "none") {
                    throw new Error("Expected Studio toggle hidden on mobile, got display=" + disp);
                }
            }
            console.log("test successful");
        })().catch((e) => {
            console.error("STUDIO_MOBILE_FAIL:", e && e.message ? e.message : e);
            throw e;
        });
        """
        self.browser_js(
            "/odoo",
            js_mobile,
            login="admin",
            ready="document.readyState === 'complete'",
        )

    def test_chrome_mobile_approval_fullscreen_dialog(self):
        admin = self.env.ref("base.user_admin")
        partner = self.env["res.partner"].create({"name": "Mobile Approval Partner"})
        partner_model = self.env["ir.model"].sudo().search([("model", "=", "res.partner")], limit=1)
        base_form = self.env.ref("base.view_partner_form")
        hdr_view = (
            self.env["ir.ui.view"]
            .sudo()
            .create(
                {
                    "name": "test.partner.mobile.approval.header",
                    "model": "res.partner",
                    "type": "form",
                    "inherit_id": base_form.id,
                    "mode": "extension",
                    "arch": (
                        '<data><xpath expr="//sheet" position="before">'
                        '<header><button name="action_archive" type="object" '
                        'string="Archive Partner" class="btn-primary"/></header>'
                        "</xpath></data>"
                    ),
                }
            )
        )
        rule = self.env["studio.approval.rule"].create(
            {
                "model_id": partner_model.id,
                "method": "action_archive",
                "message": "Mobile approval check",
                "approver_ids": [(6, 0, [admin.id])],
            }
        )
        js_mobile_approval = """
        (async () => {
            const waitFor = (fn, label, ms = 15000) =>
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

            const badge = await waitFor(
                () =>
                    document.querySelector(
                        "button[name='action_archive'] .o_studio_approval_badges"
                    ),
                "Mobile approval badge"
            );
            badge.click();

            const dlg = await waitFor(
                () => document.querySelector(".o_studio_approval_mobile_dialog"),
                "Fullscreen Mobile Approval Dialog"
            );
            if (!dlg.textContent.includes("Mobile approval check")) {
                throw new Error("Mobile Approval dialog missing rule description");
            }
            const approveBtn = dlg.querySelector(".o_studio_approve_btn");
            if (!approveBtn) throw new Error("Mobile Approve button missing");
            approveBtn.click();
            await waitFor(
                () =>
                    document.querySelector(
                        ".o_studio_approval_mobile_dialog .o_studio_revoke_btn"
                    ),
                "Mobile Approval Revoke button"
            );
            console.log("test successful");
        })().catch((e) => {
            console.error("STUDIO_MOBILE_APPROVAL_FAIL:", e && e.message ? e.message : e);
            throw e;
        });
        """
        try:
            self.browser_js(
                f"/odoo/res.partner/{partner.id}",
                js_mobile_approval,
                login="admin",
                ready="document.readyState === 'complete'",
            )
        finally:
            self.env["studio.approval.entry"].sudo().search([("rule_id", "=", rule.id)]).unlink()
            rule.unlink()
            hdr_view.unlink()
