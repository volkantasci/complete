// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillStart, onWillUpdateProps, proxy, t, useProps } from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { useService } from "@web/core/utils/hooks";

import {
    FilterCreatorDialog,
    RelationFieldDialog,
    SelectionValuesDialog,
    SmartButtonDialog,
} from "@web_studio/dialogs/field_config_dialogs";
import { FormCanvas } from "@web_studio/editor/canvas/form_canvas";
import { GenericViewCanvas } from "@web_studio/editor/canvas/generic_canvas";
import { KanbanCanvas } from "@web_studio/editor/canvas/kanban_canvas";
import { ListCanvas } from "@web_studio/editor/canvas/list_canvas";
import { SearchCanvas } from "@web_studio/editor/canvas/search_canvas";
import { SidebarAdd } from "@web_studio/editor/sidebar_add";
import { SidebarProperties } from "@web_studio/editor/sidebar_properties";
import { SidebarView } from "@web_studio/editor/sidebar_view";
import { XmlEditorPanel } from "@web_studio/editor/xml_editor_panel";
import {
    consumeAutoClick,
    defineFieldLabel,
    extractPresentFieldNames,
    normalizeActionViews,
    refreshSelectedNode,
    scheduleAutoClick,
} from "@web_studio/editor/studio_helpers";

const VISUAL_ADD_VIEWS = new Set(["form", "list", "kanban", "search"]);

function parseRootAttrs(arch) {
    if (!arch) {
        return {};
    }
    const doc = new DOMParser().parseFromString(arch, "application/xml");
    if (doc.querySelector("parsererror")) {
        return {};
    }
    const out = {};
    for (const a of doc.documentElement.attributes || []) {
        out[a.name] = a.value;
    }
    return out;
}

function extractPresentFields(arch) {
    return extractPresentFieldNames(arch);
}

function extractKanbanComponents(arch) {
    if (!arch) {
        return [];
    }
    const doc = new DOMParser().parseFromString(arch, "application/xml");
    if (doc.querySelector("parsererror")) {
        return [];
    }
    const found = [];
    if (doc.querySelector("aside")) {
        found.push("aside");
    }
    if (doc.querySelector("footer")) {
        found.push("footer");
    }
    if (doc.querySelector("t[t-name='menu'], .o_dropdown_kanban")) {
        found.push("menu");
    }
    if (doc.querySelector("widget[name='web_ribbon']")) {
        found.push("ribbon");
    }
    if (doc.querySelector(".oe_kanban_colorpicker")) {
        found.push("color_picker");
    }
    return found;
}

export class ViewEditor extends Component {
    static template = "web_studio.ViewEditor";
    static components = {
        FormCanvas,
        GenericViewCanvas,
        KanbanCanvas,
        ListCanvas,
        SearchCanvas,
        SidebarAdd,
        SidebarProperties,
        SidebarView,
        XmlEditorPanel,
    };

    props = useProps({
        resModel: t.string(),
        viewType: t.string(),
        resId: t.any().optional(),
        editedAction: t.any().optional(),
        onHistoryChange: t.function(),
        onSaveStatus: t.function(),
        registerHistoryApi: t.function().optional(),
    });

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.notification = useService("notification");

        this.state = proxy({
            loading: true,
            sidebarTab: VISUAL_ADD_VIEWS.has(this.props.viewType) ? "add" : "view",
            mainViewId: false,
            studioViewId: false,
            studioViewArch: "<data/>",
            arch: "",
            modelFields: {},
            fieldCatalog: {},
            sampleRecord: null,
            sampleRecordId: this.props.resId || false,
            sampleRecords: [],
            o2mSampleRows: {},
            m2mTagNames: {},
            selectedNode: null,
            showInvisible: false,
            xmlEditorOpen: false,
            activeDragPayload: null,
            rev: 0,
            historyStack: [],
            historyIndex: -1,
            pendingAutoClickXpath: null,
        });

        if (this.props.registerHistoryApi) {
            this.props.registerHistoryApi({
                undo: () => this.undo(),
                redo: () => this.redo(),
            });
        }

        onWillStart(async () => {
            await this.loadView(this.props.resModel, this.props.viewType, this.props.resId);
        });
        onWillUpdateProps(async (nextProps) => {
            if (
                nextProps.resModel !== this.props.resModel ||
                nextProps.viewType !== this.props.viewType
            ) {
                this.state.selectedNode = null;
                this.state.xmlEditorOpen = false;
                this.state.sidebarTab = VISUAL_ADD_VIEWS.has(nextProps.viewType) ? "add" : "view";
                await this.loadView(nextProps.resModel, nextProps.viewType, nextProps.resId);
            }
        });
    }

    get supportsAddTab() {
        return VISUAL_ADD_VIEWS.has(this.props.viewType);
    }

    get rootAttrs() {
        return parseRootAttrs(this.state.arch);
    }

    get presentFieldNames() {
        return extractPresentFields(this.state.arch);
    }

    get presentKanbanComponents() {
        return extractKanbanComponents(this.state.arch);
    }

    _notifyHistory() {
        this.props.onHistoryChange({
            canUndo: this.state.historyIndex > 0,
            canRedo: this.state.historyIndex < this.state.historyStack.length - 1,
        });
    }

    get actionSearchViewId() {
        const act = this.props.editedAction;
        if (!act || !act.search_view_id) {
            return false;
        }
        return Array.isArray(act.search_view_id) ? act.search_view_id[0] : act.search_view_id;
    }

    _resolveActionViewId(viewType) {
        const act = this.props.editedAction;
        if (!act) {
            return false;
        }
        if (viewType === "search") {
            return this.actionSearchViewId || false;
        }
        if (Array.isArray(act.views)) {
            const pair = act.views.find((p) => p && p[1] === viewType);
            if (pair && pair[0]) {
                return pair[0];
            }
        }
        return false;
    }

    async loadView(resModel, viewType, resId) {
        this.state.loading = true;
        try {
            const actionViewId = this._resolveActionViewId(viewType);
            const info = await rpc("/web_studio/get_studio_view_arch", {
                model: resModel,
                view_type: viewType,
                view_id: actionViewId || false,
            });
            this.state.mainViewId = (info && info.main_view_id) || actionViewId || false;
            this.state.studioViewId = (info && info.studio_view_id) || false;
            this.state.studioViewArch = (info && info.studio_view_arch) || "<data/>";

            const viewData = await this.orm.call(
                resModel,
                "get_views",
                [[[this.state.mainViewId || false, viewType]]],
                { context: { studio: true, no_address_format: true } }
            );
            const vinfo = viewData && viewData.views && viewData.views[viewType];
            const modelInfo = viewData && viewData.models && viewData.models[resModel];
            this.state.arch = (vinfo && vinfo.arch) || "";
            const viewFields = (modelInfo && modelInfo.fields) || {};
            let fullFields = {};
            try {
                fullFields =
                    (await this.orm.call(resModel, "fields_get", [], {
                        attributes: [
                            "string",
                            "type",
                            "relation",
                            "selection",
                            "required",
                            "readonly",
                            "searchable",
                            "store",
                            "help",
                        ],
                    })) || {};
            } catch {
                fullFields = {};
            }
            // Keep the complete fields_get catalog separate from the per-view field
            // metadata: after an edit the response only carries view-used fields, and
            // replacing the catalog would empty the Existing Fields list (item 8).
            this.state.fieldCatalog = { ...fullFields, ...viewFields };
            this.state.modelFields = { ...this.state.fieldCatalog };
            if (!this.state.mainViewId && vinfo && vinfo.id) {
                this.state.mainViewId = vinfo.id;
            }

            this.state.historyStack = [this.state.studioViewArch];
            this.state.historyIndex = 0;
            this._notifyHistory();

            await this._loadSampleRecords(resModel, viewType, resId);
            this._consumePendingAutoClick();
        } finally {
            this.state.loading = false;
        }
    }

    /**
     * Replay a pending click after a view remount (R27).  The pending target is cleared before
     * locating the node in the recompiled architecture: a missing or ambiguous node is dropped
     * once and never replayed on later remounts; a unique match selects the node.
     */
    _consumePendingAutoClick() {
        const outcome = consumeAutoClick(this.state, this.state.arch);
        if (!outcome.replay || !outcome.node) {
            return;
        }
        const node = outcome.node;
        const attrs = {};
        for (const attr of node.attributes || []) {
            attrs[attr.name] = attr.value;
        }
        const synthetic = { tag: node.tagName, attrs, xpath: outcome.pending };
        defineFieldLabel(synthetic);
        this.state.selectedNode = synthetic;
        this.state.sidebarTab = "properties";
    }

    /** Register a click on a node so that it is replayed after the next view remount. */
    scheduleAutoClick(xpath) {
        scheduleAutoClick(this.state, xpath);
    }

    async _loadSampleRecords(resModel, viewType, resId) {
        const allFields = this.state.modelFields || {};
        const archFields = extractPresentFields(this.state.arch);
        const readFields = Array.from(new Set(["display_name", ...archFields])).filter((f) => {
            const meta = allFields[f];
            return Boolean(meta && meta.type !== "binary");
        });
        this.state.o2mSampleRows = {};
        this.state.m2mTagNames = {};
        if (!readFields.length) {
            this.state.sampleRecord = null;
            this.state.sampleRecords = [];
            return;
        }
        try {
            if (viewType === "list") {
                const rows = await this.orm.searchRead(resModel, [], readFields.slice(0, 30), {
                    limit: 12,
                });
                this.state.sampleRecords = rows || [];
            } else if (viewType === "form" || viewType === "kanban") {
                const domain = resId ? [["id", "=", Number(resId)]] : [];
                let rows = await this.orm.searchRead(resModel, domain, readFields, {
                    limit: 1,
                });
                if ((!rows || !rows.length) && resId) {
                    rows = await this.orm.searchRead(resModel, [], readFields, {
                        limit: 1,
                    });
                }
                this.state.sampleRecord = (rows && rows[0]) || null;
                this.state.sampleRecordId = this.state.sampleRecord
                    ? this.state.sampleRecord.id
                    : false;
                if (this.state.sampleRecord && viewType === "form") {
                    await this._loadO2mSamples(this.state.sampleRecord, allFields);
                }
                if (this.state.sampleRecord && viewType === "kanban") {
                    await this._loadM2mTagNames(this.state.sampleRecord, allFields);
                }
            }
        } catch {
            this.state.sampleRecord = null;
            this.state.sampleRecords = [];
        }
    }

    async _loadO2mSamples(rec, allFields) {
        if (!this.state.arch) {
            return;
        }
        const doc = new DOMParser().parseFromString(this.state.arch, "application/xml");
        if (doc.querySelector("parsererror")) {
            return;
        }
        const loaded = {};
        for (const fEl of Array.from(doc.querySelectorAll("notebook field"))) {
            if (fEl.parentElement && fEl.parentElement.closest("field")) {
                continue;
            }
            const fname = fEl.getAttribute("name");
            const meta = fname && allFields[fname];
            if (!meta || meta.type !== "one2many" || !meta.relation) {
                continue;
            }
            const ids = Array.isArray(rec[fname]) ? rec[fname].slice(0, 8) : [];
            if (!ids.length) {
                loaded[fname] = [];
                continue;
            }
            const subList = fEl.querySelector("list, tree");
            const subNames = [];
            if (subList) {
                for (const child of Array.from(subList.children)) {
                    const tag = child.tagName && child.tagName.toLowerCase();
                    const candidates =
                        tag === "field"
                            ? [child]
                            : tag === "column"
                              ? Array.from(child.querySelectorAll(":scope > field"))
                              : [];
                    for (const c of candidates) {
                        const ci = c.getAttribute("column_invisible");
                        const opt = c.getAttribute("optional");
                        const widget = c.getAttribute("widget");
                        const cname = c.getAttribute("name");
                        if (
                            !cname ||
                            widget === "handle" ||
                            ci === "1" ||
                            ci === "True" ||
                            ci === "true" ||
                            opt === "hide"
                        ) {
                            continue;
                        }
                        if (!subNames.includes(cname)) {
                            subNames.push(cname);
                        }
                    }
                }
            }
            if (subList && subList.querySelector("field[name='display_type']")) {
                if (!subNames.includes("display_type")) {
                    subNames.push("display_type");
                }
            }
            const reqCols = Array.from(
                new Set(["display_name", ...(subNames.length ? subNames.slice(0, 20) : [])])
            );
            try {
                const subRows = await this.orm.searchRead(
                    meta.relation,
                    [["id", "in", ids]],
                    reqCols,
                    { limit: 8 }
                );
                // Resolve many2many tag/tax column display names (e.g. tax_ids -> "15%")
                let comodelFields = {};
                try {
                    comodelFields =
                        (await this.orm.call(meta.relation, "fields_get", [reqCols], {
                            attributes: ["type", "relation"],
                        })) || {};
                } catch {
                    comodelFields = {};
                }
                for (const colName of reqCols) {
                    const cmeta = comodelFields[colName];
                    if (!cmeta || cmeta.type !== "many2many" || !cmeta.relation) {
                        continue;
                    }
                    const idSet = new Set();
                    for (const r of subRows) {
                        if (Array.isArray(r[colName])) {
                            r[colName].forEach((id) => idSet.add(id));
                        }
                    }
                    if (!idSet.size) {
                        continue;
                    }
                    try {
                        const targets = await this.orm.searchRead(
                            cmeta.relation,
                            [["id", "in", Array.from(idSet)]],
                            ["display_name"],
                            { limit: 30 }
                        );
                        const nameById = Object.fromEntries(
                            targets.map((t) => [t.id, t.display_name])
                        );
                        for (const r of subRows) {
                            if (Array.isArray(r[colName])) {
                                r[`__studio_names_${colName}`] = r[colName]
                                    .map((id) => nameById[id])
                                    .filter(Boolean);
                            }
                        }
                    } catch {
                        // ignore unreadable comodel targets
                    }
                }
                loaded[fname] = subRows;
            } catch {
                loaded[fname] = [];
            }
        }
        this.state.o2mSampleRows = loaded;
    }

    async _loadM2mTagNames(rec, allFields) {
        const tagMap = {};
        for (const [fname, meta] of Object.entries(allFields)) {
            if (meta.type === "many2many" && meta.relation && Array.isArray(rec[fname]) && rec[fname].length) {
                if (fname.includes("category") || fname.includes("tag")) {
                    try {
                        const rows = await this.orm.searchRead(
                            meta.relation,
                            [["id", "in", rec[fname].slice(0, 6)]],
                            ["display_name"],
                            { limit: 6 }
                        );
                        tagMap[fname] = rows.map((r) => r.display_name).filter(Boolean);
                    } catch {
                        // ignore non-readable tag relations
                    }
                }
            }
        }
        this.state.m2mTagNames = tagMap;
    }

    async reloadViewData() {
        await this.loadView(this.props.resModel, this.props.viewType, this.state.sampleRecordId);
    }

    setSidebarTab(tab) {
        this.state.sidebarTab = tab;
    }

    onToggleShowInvisible(val) {
        this.state.showInvisible = Boolean(val);
    }

    onSelectNode(node) {
        this.state.selectedNode = node;
        this.state.sidebarTab = "properties";
    }

    onDragPayload(payload) {
        this.state.activeDragPayload = payload;
    }

    onClearDragPayload() {
        this.state.activeDragPayload = null;
    }

    async applyOperation(operation) {
        if (!this.state.mainViewId) {
            return;
        }
        this.props.onSaveStatus("saving");
        try {
            const res = await rpc("/web_studio/edit_view", {
                view_id: this.state.mainViewId,
                studio_view_arch: this.state.studioViewArch,
                operations: [operation],
                model: this.props.resModel,
            });
            this._applyEditResponse(res, true);
            this.props.onSaveStatus("saved");
        } catch (err) {
            this.props.onSaveStatus("error");
            this.notification.add(
                (err && err.data && err.data.message) || err.message || "Could not update view.",
                { type: "danger" }
            );
        }
    }

    _applyEditResponse(res, pushHistory) {
        if (!res) {
            return;
        }
        const vinfo = res.views && res.views[this.props.viewType];
        const minfo = res.models && res.models[this.props.resModel];
        if (vinfo && vinfo.arch) {
            this.state.arch = vinfo.arch;
        }
        if (minfo && minfo.fields) {
            this.state.fieldCatalog = { ...this.state.fieldCatalog, ...minfo.fields };
            this.state.modelFields = { ...this.state.fieldCatalog, ...minfo.fields };
        }
        if (res.studio_view_id) {
            this.state.studioViewId = res.studio_view_id;
        }
        if (res.studio_view_arch !== undefined) {
            this.state.studioViewArch = res.studio_view_arch;
            if (pushHistory) {
                const trimmed = this.state.historyStack.slice(0, this.state.historyIndex + 1);
                trimmed.push(res.studio_view_arch);
                this.state.historyStack = trimmed;
                this.state.historyIndex = trimmed.length - 1;
                this._notifyHistory();
            }
        }
        // Re-resolve the selected node from the reloaded arch so the properties
        // sidebar reflects the saved state (item 2).
        if (this.state.selectedNode) {
            this.state.selectedNode = refreshSelectedNode(
                this.state.arch,
                this.state.selectedNode
            );
        }
        this.state.rev += 1;
    }

    async undo() {
        if (this.state.historyIndex <= 0 || !this.state.studioViewId) {
            return;
        }
        this.state.historyIndex -= 1;
        const arch = this.state.historyStack[this.state.historyIndex];
        await this._writeHistoryArch(arch);
    }

    async redo() {
        if (
            this.state.historyIndex >= this.state.historyStack.length - 1 ||
            !this.state.studioViewId
        ) {
            return;
        }
        this.state.historyIndex += 1;
        const arch = this.state.historyStack[this.state.historyIndex];
        await this._writeHistoryArch(arch);
    }

    async _writeHistoryArch(arch) {
        this.props.onSaveStatus("saving");
        try {
            const res = await rpc("/web_studio/edit_view_arch", {
                view_id: this.state.studioViewId,
                view_arch: arch,
            });
            this._applyEditResponse(res, false);
            this._notifyHistory();
            this.props.onSaveStatus("saved");
        } catch {
            this.props.onSaveStatus("error");
        }
    }

    _defaultTargetForInsert() {
        if (this.props.viewType === "list") {
            return { xpath: "//list", position: "inside" };
        }
        if (this.props.viewType === "kanban") {
            return { xpath: "//templates/t[@t-name='card']/main", position: "inside" };
        }
        return { xpath: "//sheet/group/group[1]", position: "inside" };
    }

    _insertNewFieldWithDialogs(fieldSpec, targetXpath, position) {
        const ftype = fieldSpec.ttype || fieldSpec.type;
        const widget = fieldSpec.widget || null;
        const baseAttrs = widget ? { widget } : {};
        if (this.props.viewType === "list") {
            baseAttrs.optional = "show";
        }
        if (ftype === "selection" && !widget) {
            this.dialog.add(SelectionValuesDialog, {
                onConfirm: (selection) => {
                    this.applyOperation({
                        type: "add",
                        target: { xpath_info: targetXpath },
                        position,
                        node: {
                            tag: "field",
                            attrs: baseAttrs,
                            field_description: {
                                type: "selection",
                                string: fieldSpec.label,
                                selection,
                            },
                        },
                    });
                },
            });
            return;
        }
        if (ftype === "many2one" || ftype === "many2many" || ftype === "one2many" || ftype === "related") {
            this.dialog.add(RelationFieldDialog, {
                title: _t("Configure %s", fieldSpec.label),
                mode: ftype,
                resModel: this.props.resModel,
                onConfirm: (extra) => {
                    this.applyOperation({
                        type: "add",
                        target: { xpath_info: targetXpath },
                        position,
                        node: {
                            tag: "field",
                            attrs: baseAttrs,
                            field_description: {
                                type: ftype === "related" ? "char" : ftype,
                                string: fieldSpec.label,
                                widget,
                                ...extra,
                            },
                        },
                    });
                },
            });
            return;
        }
        const fdesc = {
            type: ftype,
            string: fieldSpec.label,
            widget,
        };
        if (fieldSpec.type === "selection_priority") {
            fdesc.selection = [
                ["0", "Normal"],
                ["1", "High"],
            ];
        }
        this.applyOperation({
            type: "add",
            target: { xpath_info: targetXpath },
            position,
            node: {
                tag: "field",
                attrs: baseAttrs,
                field_description: fdesc,
            },
        });
    }

    onDropAt(targetXpath, position, ev) {
        let payload = this.state.activeDragPayload;
        if (!payload && ev && ev.dataTransfer) {
            try {
                payload = JSON.parse(ev.dataTransfer.getData("application/x-studio-drag") || "null");
            } catch {
                payload = null;
            }
        }
        this.state.activeDragPayload = null;
        if (!payload) {
            return;
        }
        if (payload.kind === "new_field") {
            this._insertNewFieldWithDialogs(payload.fieldSpec, targetXpath, position);
        } else if (payload.kind === "existing_field") {
            const attrs = { name: payload.field.name };
            if (this.props.viewType === "list") {
                attrs.optional = "show";
            }
            this.applyOperation({
                type: "add",
                target: { xpath_info: targetXpath },
                position,
                node: { tag: "field", attrs },
            });
        } else if (payload.kind === "move") {
            const src = payload.node || {};
            const srcXpath = src.xpath;
            if (!srcXpath || srcXpath === targetXpath) {
                return;
            }
            this.applyOperation({
                type: "move",
                node: { tag: src.tag || "field", attrs: src.attrs || {}, xpath_info: srcXpath },
                target: { xpath_info: targetXpath },
                position,
            });
        } else if (payload.kind === "component") {
            this._insertComponent(payload.component, targetXpath, position);
        }
    }

    onQuickInsertNewField(fieldSpec) {
        const def = this._defaultTargetForInsert();
        this._insertNewFieldWithDialogs(fieldSpec, def.xpath, def.position);
    }

    onQuickInsertExisting(field) {
        if (this.props.viewType === "search") {
            this.applyOperation({
                type: "add",
                target: { xpath_info: "//search" },
                position: "inside",
                node: { tag: "field", attrs: { name: field.name } },
            });
            return;
        }
        const def = this._defaultTargetForInsert();
        const attrs = { name: field.name };
        if (this.props.viewType === "list") {
            attrs.optional = "show";
        }
        this.applyOperation({
            type: "add",
            target: { xpath_info: def.xpath },
            position: def.position,
            node: { tag: "field", attrs },
        });
    }

    onQuickInsertComponent(comp) {
        const def = this._defaultTargetForInsert();
        this._insertComponent(comp, def.xpath, def.position);
    }

    _insertComponent(comp, targetXpath, position) {
        if (comp.id === "notebook" || comp.id === "group") {
            this.applyOperation({
                type: "add",
                target: { xpath_info: "//sheet" },
                position: "inside",
                node: { tag: comp.id, attrs: {} },
            });
        } else if (comp.id === "menu") {
            this.applyOperation({ type: "kanban_menu" });
        } else if (comp.id === "color_picker") {
            this.applyOperation({ type: "kanban_colorpicker" });
        } else if (comp.id === "filter") {
            this.dialog.add(FilterCreatorDialog, {
                onConfirm: ({ string, domain }) => {
                    this.applyOperation({
                        type: "add",
                        target: { xpath_info: "//search" },
                        position: "inside",
                        node: {
                            tag: "filter",
                            attrs: {
                                name: `studio_filter_${Date.now().toString(36)}`,
                                string,
                                domain,
                            },
                        },
                    });
                },
            });
        } else if (comp.id === "separator") {
            this.applyOperation({
                type: "add",
                target: { xpath_info: "//search" },
                position: "inside",
                node: { tag: "separator", attrs: {} },
            });
        }
    }

    onDropSearch(section, ev) {
        let payload = this.state.activeDragPayload;
        if (!payload && ev && ev.dataTransfer) {
            try {
                payload = JSON.parse(ev.dataTransfer.getData("application/x-studio-drag") || "null");
            } catch {
                payload = null;
            }
        }
        this.state.activeDragPayload = null;
        if (!payload) {
            return;
        }
        if (payload.kind === "component") {
            this._insertComponent(payload.component, "//search", "inside");
        } else if (payload.kind === "existing_field") {
            const f = payload.field;
            if (section === "autocomplete") {
                this.applyOperation({
                    type: "add",
                    target: { xpath_info: "//search" },
                    position: "inside",
                    node: { tag: "field", attrs: { name: f.name } },
                });
            } else if (section === "groupby") {
                this.applyOperation({
                    type: "add",
                    target: { xpath_info: "//search" },
                    position: "inside",
                    node: {
                        tag: "filter",
                        attrs: {
                            name: `studio_group_${f.name}`,
                            string: f.string,
                            context: `{'group_by': '${f.name}'}`,
                        },
                    },
                });
            } else if (section === "filters" && (f.type === "date" || f.type === "datetime")) {
                this.applyOperation({
                    type: "add",
                    target: { xpath_info: "//search" },
                    position: "inside",
                    node: {
                        tag: "filter",
                        attrs: {
                            name: `studio_date_${f.name}`,
                            string: f.string,
                            date: f.name,
                        },
                    },
                });
            }
        }
    }

    onAddButton(placement) {
        this.dialog.add(SmartButtonDialog, {
            onConfirm: ({ string, name }) => {
                if (placement === "header") {
                    this.applyOperation({
                        type: "add_header_button",
                        string,
                        name,
                        button_type: "object",
                    });
                } else {
                    this.applyOperation({
                        type: "add",
                        target: { xpath_info: placement === "stat" ? "//sheet" : "//list" },
                        position: "inside",
                        node: {
                            tag: "button",
                            attrs: { string, name, type: "object" },
                        },
                    });
                }
            },
        });
    }

    onAddStage() {
        this.notification.add(_t("Use Edit Stages in Properties to configure pipeline stages."), {
            type: "info",
        });
    }

    onAddStatusbar() {
        this.applyOperation({ type: "statusbar" });
    }

    onAddPicture() {
        this.applyOperation({ type: "avatar_image" });
    }

    onAddTab() {
        this.applyOperation({
            type: "add",
            target: { xpath_info: "//notebook" },
            position: "inside",
            node: { tag: "page", attrs: { string: "New Page" } },
        });
    }

    onAddChatter() {
        this.applyOperation({ type: "chatter" });
    }

    async onOpenViewMore() {
        if (!this.state.mainViewId) {
            return;
        }
        await this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "ir.ui.view",
            res_id: this.state.mainViewId,
            views: [[false, "form"]],
            target: "new",
        });
    }

    onOpenXmlEditor() {
        this.state.xmlEditorOpen = !this.state.xmlEditorOpen;
    }

    onCloseXmlEditor() {
        this.state.xmlEditorOpen = false;
    }

    async onXmlSaved() {
        await this.reloadViewData();
    }

    onRestoreDefaultView() {
        if (!this.state.mainViewId) {
            return;
        }
        this.dialog.add(ConfirmationDialog, {
            title: _t("Restore Default View"),
            body: _t("Remove all Studio customizations on this view and restore the original layout?"),
            confirmLabel: _t("Restore Default View"),
            confirm: async () => {
                const res = await rpc("/web_studio/restore_default_view", {
                    view_id: this.state.mainViewId,
                });
                this.state.selectedNode = null;
                this._applyEditResponse(res, true);
                this.notification.add(_t("Default view restored."), { type: "success" });
            },
            cancel: () => {},
        });
    }
}
