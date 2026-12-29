# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
# ruff: noqa: E501

import json

from markupsafe import Markup
from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestKnowledgeHttpAndPortal(HttpCase):
    """Verify Knowledge HTTP/JSON-RPC routes, HMAC invitations, threads, and Portal isolation."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Users = cls.env["res.users"].with_context(
            no_reset_password=True,
            knowledge_skip_onboarding_article=True,
        )
        cls.internal_user = Users.create(
            {
                "name": "Knowledge Engineer",
                "login": "knowledge_eng_http",
                "password": "knowledge_eng_http",
                "email": "knowledge_eng_http@example.com",
                "group_ids": [
                    (
                        6,
                        0,
                        [
                            cls.env.ref("base.group_user").id,
                            cls.env.ref("base.group_user_regular").id,
                        ],
                    )
                ],
            }
        )
        cls.portal_user = Users.create(
            {
                "name": "Portal Tester",
                "login": "portal_tester_k",
                "password": "portal_tester_k",
                "email": "portal_tester_k@example.com",
                "group_ids": [(6, 0, [cls.env.ref("base.group_portal").id])],
            }
        )
        cls.external_partner = cls.env["res.partner"].create(
            {"name": "Unregistered Invite Guest", "email": "unreg_guest@example.com"}
        )

    def _jsonrpc_call(self, route, params):
        res = self.url_open(
            route,
            data=json.dumps({"jsonrpc": "2.0", "method": "call", "params": params}),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(res.status_code, 200)
        return res.json()

    def test_routes_portal_access_and_hmac_invite(self):
        Article = self.env["knowledge.article"]
        ws = Article.create(
            {
                "name": "Internal Handbook",
                "internal_permission": "write",
                "body": "<h1>Internal Handbook</h1><p>Internal engineering standards.</p>",
            }
        )
        private_admin = Article.create(
            {
                "name": "Admin Secret Draft",
                "internal_permission": "none",
                "body": "<h1>Admin Secret Draft</h1><p>Strictly confidential.</p>",
                "article_member_ids": [
                    (0, 0, {"partner_id": self.env.user.partner_id.id, "permission": "write"}),
                ],
            }
        )
        shared = Article.create(
            {
                "name": "Partner Catalog",
                "internal_permission": "none",
                "body": "<h1>Partner Catalog</h1><h2>Overview</h2><p>Shared portal reference.</p>",
                "article_member_ids": [
                    (0, 0, {"partner_id": self.env.user.partner_id.id, "permission": "write"}),
                    (0, 0, {"partner_id": self.portal_user.partner_id.id, "permission": "write"}),
                    (0, 0, {"partner_id": self.external_partner.id, "permission": "read"}),
                ],
            }
        )
        ext_member = shared.article_member_ids.filtered(
            lambda m: m.partner_id == self.external_partner
        )
        invite_hash = ext_member._get_invitation_hash()

        # Public unregistered external invitee -> redirected to /web/signup with token
        res_invite = self.url_open(
            f"/knowledge/article/invite/{ext_member.id}/{invite_hash}",
            allow_redirects=False,
        )
        self.assertEqual(res_invite.status_code, 303)
        self.assertIn("/web/signup", res_invite.headers.get("Location", ""))
        self.assertIn("token=", res_invite.headers.get("Location", ""))

        # Invalid HMAC hash -> 403
        res_bad = self.url_open(
            f"/knowledge/article/invite/{ext_member.id}/invalid-hash",
            allow_redirects=False,
        )
        self.assertEqual(res_bad.status_code, 403)

        # Portal user cannot access unshared Workspace or Admin Private articles (403)
        self.authenticate("portal_tester_k", "portal_tester_k")
        self.assertEqual(
            self.url_open(f"/knowledge/article/{ws.id}", allow_redirects=False).status_code,
            403,
        )
        self.assertEqual(
            self.url_open(
                f"/knowledge/article/{private_admin.id}", allow_redirects=False
            ).status_code,
            403,
        )

        # Portal user CAN open shared article standalone Portal WebClient (200)
        res_ok = self.url_open(f"/knowledge/article/{shared.id}", allow_redirects=False)
        self.assertEqual(res_ok.status_code, 200)
        self.assertIn("o_knowledge_portal_webclient", res_ok.text)
        self.assertIn("knowledge_portal_mode", res_ok.text)
        self.assertIn("knowledge_form_view_id", res_ok.text)
        self.assertIn("odoo.loadMenusPromise", res_ok.text)

        # Portal /knowledge/home renders standalone webclient cleanly
        res_portal_home = self.url_open("/knowledge/home", allow_redirects=False)
        self.assertEqual(res_portal_home.status_code, 200)
        self.assertIn("o_knowledge_portal_webclient", res_portal_home.text)

        # Non-internal user visiting /odoo/knowledge/<id> redirects to /knowledge/article/<id>
        res_redir = self.url_open(f"/odoo/knowledge/{shared.id}", allow_redirects=False)
        self.assertEqual(res_redir.status_code, 303)
        self.assertTrue(
            res_redir.headers.get("Location", "").endswith(f"/knowledge/article/{shared.id}")
        )

        # Portal user visiting /odoo/knowledge redirects to /knowledge/home
        res_home_redir = self.url_open("/odoo/knowledge", allow_redirects=False)
        self.assertEqual(res_home_redir.status_code, 303)
        self.assertTrue(res_home_redir.headers.get("Location", "").endswith("/knowledge/home"))

        # Portal user cannot call add_random_cover
        cover_err = self._jsonrpc_call(
            f"/knowledge/article/{shared.id}/add_random_cover",
            {"query": "mountains"},
        )
        self.assertIn("error", cover_err)

        # Portal user can create comment thread on shared article and post safely
        portal_thread_rpc = self._jsonrpc_call(
            "/knowledge/thread/create",
            {"article_id": shared.id, "article_anchor_text": "Shared portal reference."},
        )
        portal_thread_id = portal_thread_rpc.get("result", {}).get("id")
        self.assertTrue(portal_thread_id)

        portal_thread = (
            self.env["knowledge.article.thread"]
            .with_user(self.portal_user)
            .browse(portal_thread_id)
        )
        self.assertFalse(portal_thread._creation_message())
        posted = portal_thread.message_post(
            body=Markup("<p>Portal question on catalog</p>"),
            author_id=self.env.user.partner_id.id,  # must be forced to portal user
            subject="Ignored subject",
        )
        self.assertEqual(posted.message_type, "comment")
        self.assertEqual(posted.author_id, self.portal_user.partner_id)

    def test_internal_routes_threads_and_link_preview(self):
        Article = self.env["knowledge.article"]
        svg = b"<svg xmlns='http://www.w3.org/2000/svg' width='10' height='10'></svg>"
        att = self.env["ir.attachment"].create({"name": "preview_banner.svg", "raw": svg})
        cover = self.env["knowledge.cover"].create({"attachment_id": att.id})

        ws = Article.create(
            {
                "name": "Architecture Playbook",
                "icon": "\U0001f4d8",
                "cover_image_id": cover.id,
                "internal_permission": "write",
                "body": "<h1>Architecture Playbook</h1><h2>Overview</h2><p>Service boundaries.</p>",
            }
        )

        self.authenticate("admin", "admin")

        # Internal /knowledge/home redirects to /odoo/knowledge/<id>
        res_home = self.url_open("/knowledge/home", allow_redirects=False)
        self.assertEqual(res_home.status_code, 303)
        self.assertIn("/odoo/knowledge/", res_home.headers.get("Location", ""))

        # Internal /knowledge/article/<id>?show_resolved_threads=1 redirects to resolved action
        res_resolved_url = self.url_open(
            f"/knowledge/article/{ws.id}?show_resolved_threads=1",
            allow_redirects=False,
        )
        self.assertEqual(res_resolved_url.status_code, 303)
        self.assertIn(
            f"/odoo/action-knowledge.knowledge_article_action_form_show_resolved/{ws.id}",
            res_resolved_url.headers.get("Location", ""),
        )

        # Link preview returns article metadata with spaced summary and cover URL
        preview_rpc = self._jsonrpc_call(
            "/html_editor/link_preview_internal",
            {"preview_url": f"http://localhost/knowledge/article/{ws.id}"},
        )
        preview = preview_rpc.get("result") or {}
        self.assertEqual(preview.get("display_name"), ws.display_name)
        self.assertIn("Architecture Playbook Overview", preview.get("description", ""))
        self.assertTrue(preview.get("image_url"))

        # Thread creation, mention filtering, single-record resolve guard, and HMAC resolve
        rpc_res = self._jsonrpc_call(
            "/knowledge/thread/create",
            {
                "article_id": ws.id,
                "article_anchor_text": "Service boundaries.",
            },
        )
        thread_data = rpc_res.get("result")
        self.assertTrue(thread_data and thread_data.get("id"))
        thread = self.env["knowledge.article.thread"].browse(thread_data["id"])

        # Mention filtering only notifies explicitly mentioned partners
        msg = thread.message_post(
            body=Markup("<p>Please review @Knowledge Engineer</p>"),
            partner_ids=[self.internal_user.partner_id.id],
        )
        recipients = thread._notify_get_recipients(msg)
        self.assertTrue(all(r.get("id") == self.internal_user.partner_id.id for r in recipients))

        # Batch resolve on >1 threads must raise ValidationError
        second_thread = self.env["knowledge.article.thread"].create(
            {"article_id": ws.id, "article_anchor_text": "Overview"}
        )
        with self.assertRaises(ValidationError):
            (thread | second_thread).write({"is_resolved": True})

        # Missing params -> 400; invalid token -> 403; valid token -> 303 + resolved
        self.assertEqual(
            self.url_open("/knowledge/thread/resolve", allow_redirects=False).status_code,
            400,
        )
        self.assertEqual(
            self.url_open(
                f"/knowledge/thread/resolve?res_id={thread.id}&token=badtoken",
                allow_redirects=False,
            ).status_code,
            403,
        )
        resolve_token = thread._get_resolve_token()
        res_resolve = self.url_open(
            f"/knowledge/thread/resolve?res_id={thread.id}&token={resolve_token}",
            allow_redirects=False,
        )
        self.assertEqual(res_resolve.status_code, 303)
        thread.invalidate_recordset()
        self.assertTrue(thread.is_resolved)

    def test_embedded_view_create_edit_remove_actions(self):
        """Embedded list views must open New/record forms, rename and remove without errors."""
        Article = self.env["knowledge.article"]
        parent = Article.create(
            {
                "name": "Objects Playbook",
                "internal_permission": "write",
                "body": "<h1>Objects Playbook</h1>",
            }
        )
        Article.create(
            {
                "name": "Seed Item",
                "parent_id": parent.id,
                "is_article_item": True,
                "internal_permission": "write",
            }
        )
        item_list_view = self.env.ref("knowledge.knowledge_article_item_view_list")
        props = {
            "viewProps": {
                "resModel": "knowledge.article",
                "viewType": "list",
                "viewId": item_list_view.id,
                "domain": [
                    ["parent_id", "=", parent.id],
                    ["is_article_item", "=", True],
                ],
                "context": {
                    "active_id": parent.id,
                    "default_parent_id": parent.id,
                    "default_is_article_item": True,
                },
            }
        }
        embedded = (
            "<div data-embedded='view' data-embedded-props='"
            + json.dumps(props)
            + "'></div>"
        )
        parent.write({"body": f"<h1>Objects Playbook</h1>{embedded}"})

        code = """
(async () => {
    const waitFor = async (fn, label, ms = 20000) => {
        const end = Date.now() + ms;
        while (Date.now() < end) {
            const res = fn();
            if (res) return res;
            await new Promise((r) => setTimeout(r, 120));
        }
        throw new Error("Timeout waiting for " + label);
    };
    const bodyText = () => document.body.textContent || "";
    await waitFor(
        () => document.querySelector(".o_knowledge_behavior_type_embedded_view .o_list_view"),
        "embedded list view"
    );
    await waitFor(() => document.querySelector(".o_data_row"), "embedded list row");
    if (bodyText().includes("Invalid field") || document.querySelector(".o_error_dialog")) {
        throw new Error("Embedded view opened with an error");
    }

    // New button opens the item form dialog; closing it reloads the embedded view.
    document.querySelector(".o_list_button_add").click();
    const newModal = await waitFor(
        () => document.querySelector(".modal-content .o_form_view"),
        "embedded list New dialog"
    );
    if (!newModal) throw new Error("New dialog did not open");
    const newCancel = document.querySelector(".modal-footer .btn-secondary");
    if (newCancel) newCancel.click();
    await waitFor(() => !document.querySelector(".modal-content"), "New dialog closed");

    // Clicking a row opens its form dialog (selectRecord callback).
    const rowCell = document.querySelector('.o_data_row td[name="display_name"]') || document.querySelector(".o_data_row td");
    rowCell.click();
    await waitFor(() => document.querySelector(".modal-content .o_form_view"), "row form dialog");
    const rowCancel = document.querySelector(".modal-footer .btn-secondary");
    if (rowCancel) rowCancel.click();
    await waitFor(() => !document.querySelector(".modal-content"), "row dialog closed");

    // Three-dot Edit (rename) and Remove actions must work (bound handlers).
    const headerBtn = document.querySelector(".o_knowledge_embedded_view_header button");
    headerBtn.click();
    let menu = await waitFor(
        () => document.querySelector(".o-dropdown--menu .o-dropdown-item, .o-dropdown--menu .dropdown-item"),
        "embedded view actions menu"
    );
    const menuItem = (label) =>
        [...document.querySelectorAll(".o-dropdown--menu .o-dropdown-item, .o-dropdown--menu .dropdown-item")]
            .find((el) => el.textContent.trim().includes(label));
    menuItem("Edit").click();
    const renameInput = await waitFor(
        () => document.querySelector(".o_knowledge_embedded_view_header input"),
        "embedded view rename input"
    );
    renameInput.value = "Renamed Objects";
    renameInput.dispatchEvent(new Event("input", { bubbles: true }));
    renameInput.dispatchEvent(new Event("blur", { bubbles: true }));
    await waitFor(
        () => (document.querySelector(".o_knowledge_embedded_view_title")?.textContent || "").includes("Renamed Objects"),
        "embedded view renamed title"
    );

    document.querySelector(".o_knowledge_embedded_view_header button").click();
    await waitFor(
        () => document.querySelector(".o-dropdown--menu .o-dropdown-item, .o-dropdown--menu .dropdown-item"),
        "embedded view actions menu again"
    );
    menuItem("Remove").click();
    await waitFor(
        () => !document.querySelector(".o_knowledge_behavior_type_embedded_view"),
        "embedded view removed"
    );
    if (bodyText().includes("TypeError") || document.querySelector(".o_error_dialog")) {
        throw new Error("Embedded view actions raised an error");
    }
    console.log("test successful");
})().catch((err) => console.error(err));
"""
        self.browser_js(
            f"/odoo/action-knowledge.knowledge_article_action_form/{parent.id}",
            code,
            login="admin",
            timeout=120,
        )

    def test_embedded_kanban_new_and_open(self):
        """Embedded kanban New/card actions must open forms without errors."""
        Article = self.env["knowledge.article"]
        parent = Article.create(
            {
                "name": "Kanban Objects Playbook",
                "internal_permission": "write",
                "body": "<h1>Kanban Objects Playbook</h1>",
            }
        )
        Article.create(
            {
                "name": "Kanban Seed Item",
                "parent_id": parent.id,
                "is_article_item": True,
                "internal_permission": "write",
            }
        )
        kanban_view = self.env.ref("knowledge.knowledge_article_item_view_kanban")
        props = {
            "viewProps": {
                "resModel": "knowledge.article",
                "viewType": "kanban",
                "viewId": kanban_view.id,
                "domain": [
                    ["parent_id", "=", parent.id],
                    ["is_article_item", "=", True],
                ],
                "context": {
                    "active_id": parent.id,
                    "default_parent_id": parent.id,
                    "default_is_article_item": True,
                },
            }
        }
        embedded = (
            "<div data-embedded='view' data-embedded-props='"
            + json.dumps(props)
            + "'></div>"
        )
        parent.write({"body": f"<h1>Kanban Objects Playbook</h1>{embedded}"})

        code = """
(async () => {
    const waitFor = async (fn, label, ms = 20000) => {
        const end = Date.now() + ms;
        while (Date.now() < end) {
            const res = fn();
            if (res) return res;
            await new Promise((r) => setTimeout(r, 120));
        }
        throw new Error("Timeout waiting for " + label);
    };
    await waitFor(
        () => document.querySelector(".o_knowledge_behavior_type_embedded_view .o_kanban_view"),
        "embedded kanban view"
    );
    await waitFor(() => document.querySelector(".o_knowledge_behavior_type_embedded_view .o_kanban_record"), "embedded kanban card");

    // New either opens the quick-create form or the model form dialog.
    const newBtn = document.querySelector(".o_knowledge_behavior_type_embedded_view .o-kanban-button-new, .o_knowledge_behavior_type_embedded_view .o_kanban_button_new");
    if (!newBtn) throw new Error("Missing embedded kanban New button");
    newBtn.click();
    await waitFor(
        () =>
            document.querySelector(".modal-content .o_form_view") ||
            document.querySelector(".o_knowledge_behavior_type_embedded_view .o_kanban_quick_create") ||
            document.querySelector(".o_quick_create"),
        "kanban New form/quick create"
    );
    // Close quick create if present, else cancel modal.
    const quick = document.querySelector(".o_kanban_quick_create, .o_quick_create");
    if (quick) {
        const cancel = quick.querySelector("button.o_kanban_quick_create_cancel, button.btn-secondary");
        if (cancel) cancel.click();
    } else {
        const cancel = document.querySelector(".modal-footer .btn-secondary");
        if (cancel) cancel.click();
    }
    await waitFor(
        () => !document.querySelector(".modal-content") && !document.querySelector(".o_kanban_quick_create, .o_quick_create"),
        "kanban New closed"
    );

    // Clicking a card opens the record form dialog (selectRecord callback).
    const card = document.querySelector(".o_knowledge_behavior_type_embedded_view .o_kanban_record");
    card.click();
    await waitFor(() => document.querySelector(".modal-content .o_form_view"), "kanban card form dialog");
    const rowCancel = document.querySelector(".modal-footer .btn-secondary");
    if (rowCancel) rowCancel.click();
    await waitFor(() => !document.querySelector(".modal-content"), "kanban card dialog closed");
    if (document.body.textContent.includes("TypeError") || document.querySelector(".o_error_dialog")) {
        throw new Error("Embedded kanban raised an error");
    }
    console.log("test successful");
})().catch((err) => console.error(err));
"""
        self.browser_js(
            f"/odoo/action-knowledge.knowledge_article_action_form/{parent.id}",
            code,
            login="admin",
            timeout=120,
        )

    def test_readonly_embedded_view_and_first_line_delete_protection(self):
        """R30: readonly embedded view opens row forms; first body line cannot be deleted."""
        Article = self.env["knowledge.article"]
        parent = Article.create(
            {
                "name": "Readonly Embedded Playbook",
                "internal_permission": "write",
                "body": "<h1>Readonly Embedded Playbook</h1>",
            }
        )
        Article.create(
            {
                "name": "Readonly Seed Item",
                "parent_id": parent.id,
                "is_article_item": True,
                "internal_permission": "write",
            }
        )
        item_list_view = self.env.ref("knowledge.knowledge_article_item_view_list")
        props = {
            "viewProps": {
                "resModel": "knowledge.article",
                "viewType": "list",
                "viewId": item_list_view.id,
                "domain": [
                    ["parent_id", "=", parent.id],
                    ["is_article_item", "=", True],
                ],
                "context": {
                    "active_id": parent.id,
                    "default_parent_id": parent.id,
                    "default_is_article_item": True,
                },
            }
        }
        embedded = (
            "<div data-embedded='view' data-embedded-props='"
            + json.dumps(props)
            + "'></div>"
        )
        parent.write({"body": f"<h1>Readonly Embedded Playbook</h1>{embedded}"})

        # Lock the article: the editor body becomes read-only, exercising the
        # read-only embedded-view path while the form view still resolves.
        parent.action_set_lock()
        parent.invalidate_recordset(["is_locked"])
        self.assertTrue(parent.is_locked)

        code = """
(async () => {
    const waitFor = async (fn, label, ms = 25000) => {
        const end = Date.now() + ms;
        while (Date.now() < end) {
            const res = fn();
            if (res) return res;
            await new Promise((r) => setTimeout(r, 120));
        }
        throw new Error("Timeout waiting for " + label);
    };
    await waitFor(
        () => document.querySelector(".o_knowledge_behavior_type_embedded_view .o_list_view"),
        "readonly embedded list view"
    );
    await waitFor(
        () => document.querySelector(".o_knowledge_behavior_type_embedded_view .o_data_row"),
        "readonly embedded list row"
    );
    const rowCell =
        document.querySelector('.o_knowledge_behavior_type_embedded_view .o_data_row td[name="display_name"]') ||
        document.querySelector(".o_knowledge_behavior_type_embedded_view .o_data_row td");
    rowCell.click();
    await waitFor(
        () => document.querySelector(".modal-content .o_form_view"),
        "readonly embedded row form dialog"
    );
    const cancel = document.querySelector(".modal-footer .btn-secondary");
    if (cancel) cancel.click();
    await waitFor(() => !document.querySelector(".modal-content"), "row dialog closed");
    if (document.body.textContent.includes("TypeError") || document.querySelector(".o_error_dialog")) {
        throw new Error("Readonly embedded view raised an error");
    }
    console.log("test successful");
})().catch((err) => console.error(err));
"""
        self.browser_js(
            f"/odoo/action-knowledge.knowledge_article_action_form/{parent.id}",
            code,
            login="admin",
            timeout=120,
        )

    def test_first_line_deletion_protection(self):
        """R30: Backspace at the very start of the leading H1 keeps the title line."""
        Article = self.env["knowledge.article"]
        article = Article.create(
            {
                "name": "Protected First Line",
                "internal_permission": "write",
                "body": "<h1>Protected First Line</h1><p>Body content here.</p>",
            }
        )
        code = """
(async () => {
    const waitFor = async (fn, label, ms = 25000) => {
        const end = Date.now() + ms;
        while (Date.now() < end) {
            const res = fn();
            if (res) return res;
            await new Promise((r) => setTimeout(r, 120));
        }
        throw new Error("Timeout waiting for " + label);
    };
    const editable = await waitFor(
        () => document.querySelector(".o_knowledge_editor_editable"),
        "knowledge editor editable"
    );
    const h1 = await waitFor(
        () => editable.querySelector("h1"),
        "leading H1 editor line"
    );
    editable.focus();
    // Place the caret at the very beginning of the H1 text.
    const range = document.createRange();
    range.setStart(h1.firstChild, 0);
    range.collapse(true);
    const sel = window.getSelection();
    sel.removeAllRanges();
    sel.addRange(range);
    if (!editable.contains(document.activeElement) && document.activeElement !== editable) {
        throw new Error("Editable did not receive focus: " + (document.activeElement?.className || document.activeElement?.tagName));
    }
    // Backspace at the very start of the H1 must not remove the title line.
    for (let i = 0; i < 3; i++) {
        document.activeElement.dispatchEvent(
            new KeyboardEvent("keydown", { key: "Backspace", code: "Backspace", bubbles: true, cancelable: true })
        );
    }
    await new Promise((r) => setTimeout(r, 300));
    const first = editable.querySelector("h1");
    if (!first || !(first.textContent || "").includes("Protected First Line")) {
        throw new Error("Leading title line was removed or altered");
    }
    // Control: Backspace inside the paragraph still deletes the previous character.
    const para = editable.querySelector("p");
    const textNode = para.firstChild;
    const end = textNode.textContent.length;
    const ctrlRange = document.createRange();
    ctrlRange.setStart(textNode, end);
    ctrlRange.collapse(true);
    const ctrlSel = window.getSelection();
    ctrlSel.removeAllRanges();
    ctrlSel.addRange(ctrlRange);
    document.activeElement.dispatchEvent(
        new KeyboardEvent("keydown", { key: "Backspace", code: "Backspace", bubbles: true, cancelable: true })
    );
    await new Promise((r) => setTimeout(r, 300));
    const ctrlText = editable.querySelector("p")?.textContent || "";
    if (ctrlText.includes("here.")) {
        throw new Error("Control backspace did not delete paragraph text: " + ctrlText);
    }
    console.log("test successful");
})().catch((err) => console.error(err));
"""
        self.browser_js(
            f"/odoo/action-knowledge.knowledge_article_action_form/{article.id}",
            code,
            login="admin",
            timeout=120,
        )

    def test_options_toggle_template_gallery_saves_before_write(self):
        """R30/A24: options toggle saves the dirty form, writes by resId, reloads, notifies."""
        Article = self.env["knowledge.article"]
        article = Article.create(
            {
                "name": "Template Toggle Article",
                "internal_permission": "write",
                "body": "<h1>Template Toggle Article</h1><p>Draft body.</p>",
            }
        )
        code = """
(async () => {
    const waitFor = async (fn, label, ms = 25000) => {
        const end = Date.now() + ms;
        while (Date.now() < end) {
            const res = fn();
            if (res) return res;
            await new Promise((r) => setTimeout(r, 120));
        }
        throw new Error("Timeout waiting for " + label);
    };
    // Dirty the form through the title input (in-line save on blur).
    const titleInput = await waitFor(
        () => document.querySelector(".o_knowledge_bc_title_input"),
        "inline title input"
    );
    const nativeSetter = Object.getOwnPropertyDescriptor(
        window.HTMLInputElement.prototype,
        "value"
    ).set;
    nativeSetter.call(titleInput, "Template Toggle Article Renamed");
    titleInput.dispatchEvent(new Event("input", { bubbles: true }));
    await waitFor(
        () => document.querySelector(".o_knowledge_save_btn") || document.querySelector(".o_knowledge_bc_title_input").value.includes("Renamed"),
        "dirty form state"
    );
    // Open the options dropdown and toggle Add to Templates.
    document.querySelector(".o_knowledge_options_btn").click();
    const addItem = await waitFor(() => {
        const items = [...document.querySelectorAll(".o_knowledge_options_menu .o-dropdown-item, .o_knowledge_options_menu .dropdown-item")];
        return items.find((el) => (el.textContent || "").includes("Add to Templates"));
    }, "Add to Templates menu item");
    addItem.click();
    await waitFor(
        () => [...document.querySelectorAll(".o_notification")].some((el) => (el.textContent || "").includes("Article added to Shared Templates")),
        "template added notification"
    );
    // After save + reload the form should no longer be dirty and the menu
    // should now offer removing it from templates.
    await waitFor(
        () => document.querySelector(".o_knowledge_bc_title_input").value === "Template Toggle Article Renamed",
        "saved renamed title reloaded"
    );
    await new Promise((r) => setTimeout(r, 400));
    document.querySelector(".o_knowledge_options_btn").click();
    const removeItem = await waitFor(() => {
        const items = [...document.querySelectorAll(".o_knowledge_options_menu .o-dropdown-item, .o_knowledge_options_menu .dropdown-item")];
        return items.find((el) => (el.textContent || "").includes("Remove from Templates"));
    }, "Remove from Templates menu item after reload");
    removeItem.click();
    await waitFor(
        () => [...document.querySelectorAll(".o_notification")].some((el) => (el.textContent || "").includes("Article removed from Shared Templates")),
        "template removed notification"
    );
    console.log("test successful");
})().catch((err) => console.error(err));
"""
        self.browser_js(
            f"/odoo/action-knowledge.knowledge_article_action_form/{article.id}",
            code,
            login="admin",
            timeout=120,
        )
        article.invalidate_recordset(["name", "is_listed_in_templates_gallery"])
        self.assertEqual(article.name, "Template Toggle Article Renamed")
        self.assertFalse(article.is_listed_in_templates_gallery)

@tagged("post_install", "-at_install")
class TestKnowledgeMobileUi(HttpCase):
    """Issue #6: the mobile Knowledge workspace never overflows horizontally and its drawers
    (sidebar, Discussions panel) stay inside the viewport, in LTR and RTL (Arabic) UIs."""

    def _probe(self, article, width, height):
        self.browser_size = f"{width}x{height}"
        code = """
(async () => {
    const waitFor = async (fn, label, ms = 25000) => {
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
    await waitFor(() => document.querySelector(".o_knowledge_main_pane"), "Knowledge main pane");
    await waitFor(() => document.querySelector(".o_knowledge_article_card"), "article card");
    await waitFor(() => document.querySelector(".o_knowledge_body_wrapper"), "body wrapper");
    const innerW = window.innerWidth;
    const docW = () => document.documentElement.scrollWidth;
    const bodyW = () => document.body.scrollWidth;
    check(docW() <= innerW, "horizontal overflow: doc " + docW() + " > " + innerW);
    check(bodyW() <= innerW, "horizontal overflow: body " + bodyW() + " > " + innerW);
    const wrapper = document.querySelector(".o_knowledge_body_wrapper");
    const wrapStyle = getComputedStyle(wrapper);
    check(wrapStyle.maxWidth === "none", "body wrapper max-width is " + wrapStyle.maxWidth);
    const wr = wrapper.getBoundingClientRect();
    check(wr.left >= -1 && wr.right <= innerW + 1, "body wrapper outside viewport: " + JSON.stringify(wr));
    const editor = wrapper.querySelector(
        ".o_knowledge_editor_editable, .o_knowledge_editor_host .o_readonly, .o_knowledge_editor_host .o_field_html"
    );
    if (editor) {
        const er = editor.getBoundingClientRect();
        check(er.left >= -1 && er.right <= innerW + 1, "editor outside viewport: " + JSON.stringify(er));
    }
    // Closed sidebar is off-screen (left in LTR, right in RTL).
    const aside = document.querySelector(".o_knowledge_aside");
    check(aside && aside.classList.contains("o_mobile_closed"), "sidebar must start closed");
    let ar = aside.getBoundingClientRect();
    check(ar.right <= 0 || ar.left >= innerW, "closed sidebar visible: " + JSON.stringify(ar));
    // Open the sidebar: it must stay inside the viewport and not widen the page.
    const showSidebar = [...document.querySelectorAll(".o_knowledge_topbar button")].find(
        (btn) => btn.querySelector('i[data-icon="left_panel_open"]')
    );
    check(showSidebar, "show-sidebar button");
    showSidebar.click();
    await waitFor(() => document.querySelector(".o_knowledge_aside.o_mobile_open"), "sidebar open");
    await new Promise((r) => setTimeout(r, 450));
    ar = aside.getBoundingClientRect();
    check(ar.left >= -1 && ar.right <= innerW + 1, "open sidebar outside viewport: " + JSON.stringify(ar));
    check(docW() <= innerW, "overflow with sidebar open: " + docW() + " > " + innerW);
    const scrim = document.querySelector(".o_knowledge_mobile_scrim");
    check(scrim, "sidebar scrim");
    scrim.click();
    await waitFor(() => document.querySelector(".o_knowledge_aside.o_mobile_closed"), "sidebar closed");
    await new Promise((r) => setTimeout(r, 450));
    ar = aside.getBoundingClientRect();
    check(ar.right <= 0 || ar.left >= innerW, "closed sidebar visible after close: " + JSON.stringify(ar));
    // Open the Discussions side panel: fixed inside the viewport, page still not overflowing.
    const discussions = [...document.querySelectorAll(".o_knowledge_topbar button")].find(
        (btn) => btn.querySelector('i[data-icon="forum"]')
    );
    check(discussions, "discussions button");
    discussions.click();
    const panel = await waitFor(
        () => document.querySelector(".o_knowledge_side_panel.o_mobile_side_panel"),
        "Discussions panel"
    );
    await new Promise((r) => setTimeout(r, 200));
    const pr = panel.getBoundingClientRect();
    check(pr.left >= -1 && pr.right <= innerW + 1, "panel outside viewport: " + JSON.stringify(pr));
    check(pr.width <= innerW, "panel wider than viewport: " + JSON.stringify(pr));
    check(docW() <= innerW, "overflow with panel open: " + docW() + " > " + innerW);
    const panelScrim = document.querySelector(".o_knowledge_mobile_scrim");
    check(panelScrim, "panel scrim");
    panelScrim.click();
    await waitFor(() => !document.querySelector(".o_knowledge_side_panel"), "panel closed");
    console.log("test successful");
})().catch((err) => console.error(err));
"""
        self.browser_js(
            f"/odoo/action-knowledge.knowledge_article_action_form/{article.id}",
            code,
            login="admin",
            timeout=120,
        )

    def _article(self):
        return self.env["knowledge.article"].create(
            {
                "name": "Mobile Layout Regression Article",
                "internal_permission": "write",
                "body": "<h1>Mobile Layout Regression</h1><p>Content wraps inside the phone viewport.</p>",
            }
        )

    def test_mobile_ltr_no_overflow_and_drawers(self):
        article = self._article()
        self._probe(article, 463, 811)
        self._probe(article, 390, 844)

    def test_mobile_rtl_no_overflow_and_drawers(self):
        admin = self.env.ref("base.user_admin")
        old_lang = admin.lang
        self.env["res.lang"]._activate_lang("ar_001")
        admin.lang = "ar_001"
        try:
            article = self._article()
            self._probe(article, 463, 811)
        finally:
            admin.lang = old_lang
