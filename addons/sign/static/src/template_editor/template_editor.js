// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillStart, proxy, signal, t, useProps } from "@odoo/owl";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

import { SignPdfCanvas } from "@sign/pdf_canvas/pdf_canvas";

function readFileAsBase64(file) {
    return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => {
            const res = String(reader.result || "");
            resolve(res.includes(",") ? res.split(",")[1] : res);
        };
        reader.onerror = reject;
        reader.readAsDataURL(file);
    });
}

export class SignTemplateEditor extends Component {
    static template = "sign.TemplateEditor";
    static components = { Dropdown, DropdownItem, SignPdfCanvas };

    props = useProps({
        action: t.object().optional(),
        actionId: t.any().optional(),
        className: t.string().optional(),
        updateActionState: t.function().optional(),
    });

    addDocInputRef = signal(null);
    replaceDocInputRef = signal(null);

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.nextTempId = -1;
        this.saveTimer = null;
        this.replaceDocTargetId = null;

        const ctx = (this.props.action && this.props.action.context) || {};
        this.templateId = ctx.id || ctx.active_id || (this.props.action && this.props.action.res_id);

        this.state = proxy({
            tpl: { documents: [], roles: [], item_types: [], tag_ids: [], all_tags: [] },
            activeDocId: null,
            expandedRoleId: null,
            selectedItemId: null,
            popoverPos: { top: 180, left: 420 },
            popDraft: {
                name: "",
                optionsText: "",
                num_options: 2,
                alignment: "left",
                required: true,
                constant: false,
            },
            editingTitle: false,
            titleDraft: "",
            saving: false,
            mobileTab: "fields",
            mobileSheetOpen: false,
        });

        onWillStart(async () => {
            await this.loadTemplate();
        });
    }

    async loadTemplate() {
        if (!this.templateId) {
            return;
        }
        let data;
        try {
            data = await this.orm.call(
                "sign.template",
                "get_template_items_roles_info",
                [[this.templateId]]
            );
        } catch {
            data = null;
        }
        if (!data || !data.id) {
            this.notification.add(
                "This template no longer exists or could not be loaded.",
                { type: "warning" }
            );
            await this.onBackToTemplates();
            return;
        }
        this.state.tpl = data || { documents: [], roles: [], item_types: [], tag_ids: [], all_tags: [] };
        const docs = this.state.tpl.documents || [];
        if (!this.state.activeDocId || !docs.some((d) => d.id === this.state.activeDocId)) {
            this.state.activeDocId = docs.length ? docs[0].id : null;
        }
        const roles = this.state.tpl.roles || [];
        if (!this.state.expandedRoleId && roles.length) {
            this.state.expandedRoleId = roles[roles.length - 1].id;
        }
    }

    get activeDocument() {
        return (this.state.tpl.documents || []).find((d) => d.id === this.state.activeDocId) || null;
    }

    get activeItems() {
        return (this.activeDocument && this.activeDocument.items) || [];
    }

    get activeRole() {
        const roles = this.state.tpl.roles || [];
        return roles.find((r) => r.id === this.state.expandedRoleId) || roles[0] || null;
    }

    get selectedItem() {
        if (!this.state.selectedItemId) {
            return null;
        }
        return this.activeItems.find((it) => it.id === this.state.selectedItemId) || null;
    }

    get availableTags() {
        const curIds = new Set((this.state.tpl.tag_ids || []).map((t) => t.id));
        return (this.state.tpl.all_tags || []).filter((t) => !curIds.has(t.id));
    }

    get popoverStyle() {
        return `top:${this.state.popoverPos.top}px; left:${this.state.popoverPos.left}px;`;
    }

    countItemsForRole(roleId) {
        let count = 0;
        for (const doc of this.state.tpl.documents || []) {
            for (const it of doc.items || []) {
                if (it.responsible_id === roleId) {
                    count++;
                }
            }
        }
        return count;
    }

    hidePlaceholder(item) {
        return ["checkbox", "radio", "strikethrough"].includes(item.item_type);
    }

    supportsAlignment(item) {
        return ["text", "textarea", "date", "stamp"].includes(item.item_type);
    }

    supportsReadonly(item) {
        return !["signature", "initial", "selection", "checkbox", "radio", "stamp"].includes(
            item.item_type
        );
    }

    selectDocument(docId) {
        this.state.activeDocId = docId;
        this.closePopover();
    }

    toggleRole(roleId) {
        this.state.expandedRoleId = this.state.expandedRoleId === roleId ? null : roleId;
    }

    toggleMobileSheet() {
        this.state.mobileSheetOpen = !this.state.mobileSheetOpen;
    }

    selectMobileTab(tab) {
        if (this.state.mobileTab === tab && this.state.mobileSheetOpen) {
            this.state.mobileSheetOpen = false;
        } else {
            this.state.mobileTab = tab;
            this.state.mobileSheetOpen = true;
        }
    }

    onDragFieldTile(ftype, role, ev) {
        if (ev.dataTransfer) {
            ev.dataTransfer.setData(
                "application/x-sign-field",
                JSON.stringify({ type_id: ftype.id, responsible_id: role.id })
            );
        }
    }

    async onQuickAddField(ftype, role) {
        if (!this.activeDocument || this.state.tpl.has_sign_requests) {
            return;
        }
        await this.onDropNewItem({
            type_id: ftype.id,
            responsible_id: role.id,
            page: 1,
            posX: 0.25,
            posY: 0.25 + ((this.activeItems.length % 8) * 0.05),
        });
    }

    async onDropNewItem(payload) {
        if (!this.activeDocument || this.state.tpl.has_sign_requests) {
            return;
        }
        const ftype = (this.state.tpl.item_types || []).find((ft) => ft.id === payload.type_id);
        const role = (this.state.tpl.roles || []).find((r) => r.id === payload.responsible_id);
        if (!ftype || !role) {
            return;
        }
        const tempId = this.nextTempId--;
        const newItem = {
            id: tempId,
            document_id: this.activeDocument.id,
            type_id: ftype.id,
            item_type: ftype.item_type,
            type_name: ftype.name,
            icon: ftype.icon,
            tip: ftype.tip,
            responsible_id: role.id,
            color_idx: role.color_idx,
            required: Boolean(ftype.required),
            constant: Boolean(ftype.constant),
            name: ftype.placeholder || ftype.name,
            page: payload.page || 1,
            posX: Number((payload.posX || 0.2).toFixed(3)),
            posY: Number((payload.posY || 0.2).toFixed(3)),
            width: Number(ftype.default_width || 0.18),
            height: Number(ftype.default_height || 0.025),
            alignment: ftype.alignment || "left",
            option_ids: [],
            num_options: ftype.item_type === "radio" ? 2 : 0,
            transaction_id: Math.abs(tempId),
        };
        this.activeDocument.items.push(newItem);
        await this._persistItems({ [String(tempId)]: newItem });
        await this.loadTemplate();
    }

    onSelectItem(item, rect) {
        this.state.selectedItemId = item.id;
        this.state.popDraft = {
            name: item.name || "",
            optionsText: (item.option_ids || []).join("\n"),
            num_options: Math.max(2, Number(item.num_options || 2)),
            alignment: item.alignment || "left",
            required: Boolean(item.required),
            constant: Boolean(item.constant),
        };
        if (rect) {
            const left = Math.min(window.innerWidth - 330, Math.max(16, rect.right + 14));
            const top = Math.min(window.innerHeight - 360, Math.max(64, rect.top - 24));
            this.state.popoverPos = { top: Math.round(top), left: Math.round(left) };
        }
    }

    closePopover() {
        this.state.selectedItemId = null;
    }

    onMoveItem(itemId, posX, posY) {
        const item = this.activeItems.find((i) => i.id === itemId);
        if (!item) {
            return;
        }
        item.posX = posX;
        item.posY = posY;
        this._schedulePersist(item);
    }

    onResizeItem(itemId, width, height) {
        const item = this.activeItems.find((i) => i.id === itemId);
        if (!item) {
            return;
        }
        item.width = width;
        item.height = height;
        this._schedulePersist(item);
    }

    _schedulePersist(item) {
        if (this.saveTimer) {
            clearTimeout(this.saveTimer);
        }
        this.saveTimer = setTimeout(() => {
            this._persistItems({ [String(item.id)]: item });
        }, 350);
    }

    async _persistItems(itemsDict, deletedIds = []) {
        this.state.saving = true;
        try {
            await this.orm.call("sign.template", "update_from_pdfviewer", [[this.templateId]], {
                sign_items: itemsDict,
                deleted_sign_item_ids: deletedIds,
            });
        } finally {
            this.state.saving = false;
        }
    }

    async onSavePopover() {
        const item = this.selectedItem;
        if (!item) {
            return;
        }
        item.name = this.state.popDraft.name;
        item.alignment = this.state.popDraft.alignment;
        item.required = Boolean(this.state.popDraft.required);
        item.constant = Boolean(this.state.popDraft.constant);
        const payload = { ...item };
        if (item.item_type === "selection") {
            const opts = this.state.popDraft.optionsText
                .split("\n")
                .map((s) => s.trim())
                .filter(Boolean);
            item.option_ids = opts;
            payload.options = opts;
        }
        if (item.item_type === "radio") {
            payload.num_options = Math.max(2, Number(this.state.popDraft.num_options || 2));
        }
        await this._persistItems({ [String(item.id)]: payload });
        this.closePopover();
        if (item.item_type === "radio") {
            await this.loadTemplate();
        }
    }

    async onDuplicateSelectedItem() {
        const item = this.selectedItem;
        if (!item) {
            return;
        }
        await this.onDropNewItem({
            type_id: item.type_id,
            responsible_id: item.responsible_id,
            page: item.page,
            posX: Math.min(0.85, Number(item.posX) + 0.02),
            posY: Math.min(0.92, Number(item.posY) + 0.03),
        });
        this.closePopover();
    }

    async onDeleteSelectedItem() {
        const item = this.selectedItem;
        if (!item) {
            return;
        }
        const id = item.id;
        this.activeDocument.items = this.activeItems.filter((i) => i.id !== id);
        this.closePopover();
        if (id > 0) {
            await this._persistItems({}, [id]);
        }
    }

    startRenameTemplate() {
        this.state.titleDraft = this.state.tpl.name || "";
        this.state.editingTitle = true;
    }

    async commitRenameTemplate() {
        this.state.editingTitle = false;
        const cleaned = (this.state.titleDraft || "").trim();
        if (cleaned && cleaned !== this.state.tpl.name) {
            this.state.tpl.name = cleaned;
            await this.orm.write("sign.template", [this.templateId], { name: cleaned });
        }
    }

    async onAddTag(tagId) {
        const nextIds = [...(this.state.tpl.tag_ids || []).map((t) => t.id), tagId];
        await this.orm.write("sign.template", [this.templateId], { tag_ids: [[6, 0, nextIds]] });
        await this.loadTemplate();
    }

    async onRemoveTag(tagId) {
        const nextIds = (this.state.tpl.tag_ids || []).map((t) => t.id).filter((id) => id !== tagId);
        await this.orm.write("sign.template", [this.templateId], { tag_ids: [[6, 0, nextIds]] });
        await this.loadTemplate();
    }

    onClickAddDocument() {
        const el = this.addDocInputRef();
        if (el) {
            el.value = "";
            el.click();
        }
    }

    async onAddDocumentFiles(ev) {
        const files = Array.from(ev.target.files || []);
        if (!files.length) {
            return;
        }
        const payload = [];
        for (const f of files) {
            payload.push({ name: f.name, datas: await readFileAsBase64(f) });
        }
        await this.orm.call("sign.template", "update_from_attachment_data", [
            [this.templateId],
            payload,
        ]);
        await this.loadTemplate();
    }

    onClickReplaceDocument(docId) {
        this.replaceDocTargetId = docId;
        const el = this.replaceDocInputRef();
        if (el) {
            el.value = "";
            el.click();
        }
    }

    async onReplaceDocumentFile(ev) {
        const file = ev.target.files && ev.target.files[0];
        if (!file || !this.replaceDocTargetId) {
            return;
        }
        const datas = await readFileAsBase64(file);
        const act = await this.orm.call("sign.template", "update_document", [
            [this.templateId],
            this.replaceDocTargetId,
            { name: file.name, datas },
        ]);
        if (act) {
            await this.action.doAction(act);
        }
    }

    async onRenameDocument(doc) {
        const nextName = window.prompt("Rename document:", doc.name);
        if (nextName && nextName.trim()) {
            await this.orm.call("sign.document", "update_attachment_name", [
                [doc.id],
                nextName.trim(),
            ]);
            await this.loadTemplate();
        }
    }

    async onMoveDocument(doc, delta) {
        const docs = [...(this.state.tpl.documents || [])];
        const idx = docs.findIndex((d) => d.id === doc.id);
        const swapIdx = idx + delta;
        if (swapIdx < 0 || swapIdx >= docs.length) {
            return;
        }
        [docs[idx], docs[swapIdx]] = [docs[swapIdx], docs[idx]];
        for (let i = 0; i < docs.length; i++) {
            await this.orm.write("sign.document", [docs[i].id], { sequence: i });
        }
        await this.loadTemplate();
    }

    async onDeleteDocument(doc) {
        await this.orm.unlink("sign.document", [doc.id]);
        await this.loadTemplate();
    }

    async onAddRole() {
        const created = await this.orm.call("sign.template", "create_item_and_role", [
            [this.templateId],
        ]);
        await this.loadTemplate();
        if (created && created.id) {
            this.state.expandedRoleId = created.id;
        }
    }

    async onEditRole(role) {
        await this.action.doAction(
            {
                name: "Signer Role",
                type: "ir.actions.act_window",
                res_model: "sign.item.role",
                res_id: role.id,
                views: [[false, "form"]],
                target: "new",
            },
            { onClose: () => this.loadTemplate() }
        );
    }

    async onMoveRole(role, delta) {
        const roles = [...(this.state.tpl.roles || [])];
        const idx = roles.findIndex((r) => r.id === role.id);
        const swapIdx = idx + delta;
        if (swapIdx < 0 || swapIdx >= roles.length) {
            return;
        }
        [roles[idx], roles[swapIdx]] = [roles[swapIdx], roles[idx]];
        for (let i = 0; i < roles.length; i++) {
            await this.orm.write("sign.item.role", [roles[i].id], { sequence: (i + 1) * 10 });
        }
        await this.loadTemplate();
    }

    async onDeleteRole(role) {
        const delIds = [];
        for (const doc of this.state.tpl.documents || []) {
            for (const it of doc.items || []) {
                if (it.responsible_id === role.id && it.id > 0) {
                    delIds.push(it.id);
                }
            }
        }
        if (delIds.length) {
            await this._persistItems({}, delIds);
        }
        try {
            await this.orm.unlink("sign.item.role", [role.id]);
        } catch {
            // role may still be referenced by other templates
        }
        await this.loadTemplate();
    }

    async onCreateCustomFieldType() {
        await this.action.doAction(
            {
                name: "New Signature Field",
                type: "ir.actions.act_window",
                res_model: "sign.item.type",
                views: [[false, "form"]],
                target: "new",
            },
            { onClose: () => this.loadTemplate() }
        );
    }

    async onSend(signDirectly) {
        const act = await this.orm.call("sign.template", "open_sign_send_dialog", [
            [this.templateId],
            Boolean(signDirectly),
        ]);
        await this.action.doAction(act);
    }

    async onShare() {
        const act = await this.orm.call("sign.template", "open_shared_sign_request", [
            [this.templateId],
        ]);
        await this.action.doAction(act);
    }

    async onDuplicate() {
        const act = await this.orm.call("sign.template", "action_duplicate", [[this.templateId]]);
        await this.action.doAction(act);
    }

    async onSaveAsTemplate() {
        await this.orm.write("sign.template", [this.templateId], {
            active: true,
            is_one_time_request: false,
        });
        await this.loadTemplate();
        this.notification.add("Saved to Templates library.", { type: "success" });
    }

    async onOpenConfiguration() {
        const act = await this.orm.call("sign.template", "action_template_configuration", [
            [this.templateId],
        ]);
        await this.action.doAction(act);
    }

    async onPreview() {
        const act = await this.orm.call("sign.template", "action_template_preview", [
            [this.templateId],
        ]);
        await this.action.doAction(act);
    }

    async onBackToTemplates() {
        await this.action.doAction("sign.sign_template_action");
    }
}

registry.category("actions").add("sign.Template", SignTemplateEditor);
