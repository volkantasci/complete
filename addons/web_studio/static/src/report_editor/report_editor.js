// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { useService } from "@web/core/utils/hooks";

import {
    findLanguageLabel,
    getLanguageLabel,
    isSharedLayoutContext,
    isStandardLayoutView,
    REPORT_EDITOR_OVERLAY_CSS,
    reportSelectionFromElement,
    reportSourceViewForSelection,
    reportFieldPath,
} from "@web_studio/editor/studio_helpers";

class DynamicFieldPickerDialog extends Component {
    static template = "web_studio.DynamicFieldPickerDialog";
    static components = { Dialog };

    props = useProps({
        resModel: t.string(),
        mode: t.string(), // "field" | "table"
        onConfirm: t.function(),
        close: t.function(),
    });

    setup() {
        this.orm = useService("orm");
        this.state = proxy({
            search: "",
            fields: [],
            subFields: [],
            selectedField: "",
            selectedSubField: "",
        });
        onWillStart(async () => {
            const raw = await this.orm.call(this.props.resModel, "fields_get", [[], ["string", "type", "relation"]]);
            this.state.fields = Object.entries(raw || {})
                .filter(([, m]) =>
                    this.props.mode === "table"
                        ? m.type === "one2many" || m.type === "many2many"
                        : m.type !== "binary"
                )
                .map(([name, m]) => ({
                    name,
                    string: m.string || name,
                    type: m.type,
                    relation: m.relation || "",
                }))
                .sort((a, b) => a.string.localeCompare(b.string));
            if (this.state.fields.length) {
                await this.onSelectPrimary(this.state.fields[0].name);
            }
        });
    }

    get filteredFields() {
        const q = (this.state.search || "").trim().toLowerCase();
        if (!q) {
            return this.state.fields;
        }
        return this.state.fields.filter(
            (f) => f.string.toLowerCase().includes(q) || f.name.toLowerCase().includes(q)
        );
    }

    async onSelectPrimary(fname) {
        this.state.selectedField = fname;
        this.state.selectedSubField = "";
        this.state.subFields = [];
        const picked = this.state.fields.find((f) => f.name === fname);
        if (picked && picked.relation && (picked.type === "many2one" || this.props.mode === "table")) {
            try {
                const sub = await this.orm.call(picked.relation, "fields_get", [
                    [],
                    ["string", "type"],
                ]);
                this.state.subFields = Object.entries(sub || {})
                    .filter(([, m]) => m.type !== "binary" && m.type !== "one2many")
                    .map(([name, m]) => ({ name, string: m.string || name, type: m.type }))
                    .sort((a, b) => a.string.localeCompare(b.string));
            } catch {
                this.state.subFields = [];
            }
        }
    }

    onSearchInput(ev) {
        this.state.search = ev.target.value;
    }

    onSubChange(ev) {
        this.state.selectedSubField = ev.target.value;
    }

    onConfirm() {
        if (!this.state.selectedField) {
            return;
        }
        const picked = this.state.fields.find((f) => f.name === this.state.selectedField);
        const sub = this.state.subFields.find((s) => s.name === this.state.selectedSubField);
        this.props.onConfirm({
            field: this.state.selectedField,
            fieldLabel: (picked && picked.string) || this.state.selectedField,
            subField: this.state.selectedSubField || "",
            subLabel: (sub && sub.string) || this.state.selectedSubField || "Description",
        });
        this.props.close();
    }
}

export class ReportEditor extends Component {
    static template = "web_studio.ReportEditor";

    props = useProps({
        reportId: t.number(),
        resModel: t.string(),
        onBackToReports: t.function().optional(),
    });

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.notification = useService("notification");

        this.state = proxy({
            mode: "editor", // "editor" | "preview" | "sources"
            sidebarWidth: 300,
            dirty: false,
            reportName: "",
            paperformatId: "",
            inPrintMenu: true,
            selectedGroups: [],
            paperformats: [],
            allGroups: [],
            records: [],
            recordId: false,
            pageWidthPx: 794,
            reportHtml: "",
            mainViewId: false,
            sourceViews: [],
            activeSourceId: false,
            sourceArch: "",
            undoStack: [],
            undoIndex: -1,
            iframeSelection: null,
            selectedElementCode: "",
            languages: [],
            activeLanguage: "",
            translationTerms: [],
        });

        onWillStart(async () => {
            await this._loadAll();
        });
    }

    async _loadAll() {
        const [data, paperformats, groups, records] = await Promise.all([
            rpc("/web_studio/load_report_editor", { report_id: this.props.reportId }),
            this.orm.searchRead("report.paperformat", [], ["id", "name"], { order: "name asc" }),
            this.orm.searchRead("res.groups", [], ["id", "display_name"], { limit: 100 }),
            this.orm.searchRead(this.props.resModel, [], ["id", "display_name"], { limit: 30 }),
        ]);
        this.state.paperformats = paperformats || [];
        this.state.allGroups = groups || [];
        this.state.records = records || [];
        if (data && data.report) {
            this.state.reportName = data.report.name || "";
            this.state.paperformatId = data.report.paperformat_id
                ? String(data.report.paperformat_id[0])
                : "";
            this.state.inPrintMenu = Boolean(data.report.binding_model_id);
            this.state.selectedGroups = (data.report.group_ids || []).map((g) => g.id);
        }
        this.state.recordId = (data && data.record_id) || (records[0] && records[0].id) || false;
        this.state.pageWidthPx = (data && data.paperformat && data.paperformat.page_width_px) || 794;
        this.state.reportHtml = (data && data.report_html) || "";
        this.state.mainViewId = (data && data.main_view_id) || false;

        const resources = await rpc("/web_studio/get_report_resources", {
            report_id: this.props.reportId,
        });
        this.state.sourceViews = (resources && resources.views) || [];
        const activeSrc =
            this.state.sourceViews.find((v) => v.id === this.state.mainViewId) ||
            this.state.sourceViews[0];
        if (activeSrc) {
            this.state.activeSourceId = activeSrc.id;
            this.state.sourceArch = activeSrc.arch || "";
            this.state.undoStack = [this.state.sourceArch];
            this.state.undoIndex = 0;
        }
    }

    get activeSourceName() {
        const found = this.state.sourceViews.find((v) => v.id === this.state.activeSourceId);
        return found ? found.name : "Template QWeb";
    }

    /**
     * Shared-layout detection (R26): the selected element is in the shared header/footer
     * context when it lies inside a header/footer block, or inside a template whose view
     * name starts with the standard web prefix.  In the rendered preview the layout's own
     * article content is outside the report's `.page` wrapper; a field inserted in the
     * report's own body stays in the document context.
     */
    get isSharedLayoutContext() {
        const sel = this.state.iframeSelection;
        if (sel) {
            if (sel.inHeaderFooter) {
                return true;
            }
            if (sel.inArticle) {
                return !sel.inReportBody;
            }
        }
        const active = this.state.sourceViews.find((v) => v.id === this.state.activeSourceId);
        return isStandardLayoutView(active);
    }

    onIframeLoad(ev) {
        const frame = ev && ev.target;
        if (!frame) {
            return;
        }
        const doc = frame.contentDocument;
        if (!doc) {
            return;
        }
        if (doc.__studioSelectionBound) {
            return;
        }
        doc.__studioSelectionBound = true;
        const clearHighlight = (cls) => {
            for (const el of doc.querySelectorAll(`.${cls}`)) {
                el.classList.remove(cls);
            }
        };
        doc.addEventListener("mouseover", (hoverEv) => {
            const target = hoverEv.target;
            if (!target || !target.closest || target.closest(".o_studio_slash_hint")) {
                return;
            }
            clearHighlight("o_studio_re_hover");
            if (target.classList) {
                target.classList.add("o_studio_re_hover");
            }
        });
        doc.addEventListener("mouseout", () => clearHighlight("o_studio_re_hover"));
        doc.addEventListener("click", (clickEv) => {
            const target = clickEv.target;
            if (!target || !target.closest) {
                return;
            }
            const selection = reportSelectionFromElement(target);
            if (!selection) {
                return;
            }
            clickEv.preventDefault();
            clearHighlight("o_studio_re_selected");
            const selectedEl = target.closest(".o_studio_re_hover") || target;
            if (selectedEl.classList) {
                selectedEl.classList.add("o_studio_re_selected");
            }
            this.state.iframeSelection = selection;
            this._mapSelectionToSource(selection);
        });
    }

    /** Map the clicked preview element to its source view and code snippet (item 5). */
    _mapSelectionToSource(selection) {
        const view = reportSourceViewForSelection(this.state.sourceViews, selection);
        const xpath = selection.oeXpath || "";
        if (!view) {
            this.state.selectedElementCode = xpath;
            return;
        }
        this.state.activeSourceId = view.id;
        this.state.sourceArch = view.arch || "";
        const lines = xpath
            .split("/")
            .filter(Boolean)
            .map((seg) => seg.replace(/\[\d+\]$/, ""));
        const tag = lines.length ? lines[lines.length - 1] : "";
        this.state.selectedElementCode = tag && view.arch ? this._extractCodeForTag(view.arch, tag) : xpath;
    }

    /** Find the first snippet of the selected tag in the template arch for the code preview. */
    _extractCodeForTag(arch, tag) {
        try {
            const doc = new DOMParser().parseFromString(arch, "application/xml");
            if (doc.querySelector("parsererror")) {
                return "";
            }
            const el = Array.from(doc.querySelectorAll(tag)).find((node) => !node.closest("t")) || doc.querySelector(tag);
            if (!el) {
                return "";
            }
            return new XMLSerializer().serializeToString(el).slice(0, 600);
        } catch {
            return "";
        }
    }

    get iframeDocumentHtml() {
        const raw = this.state.reportHtml || "<p>No preview available.</p>";
        if (this.state.mode === "preview") {
            return raw;
        }
        const editorOverlayCss = `<style>${REPORT_EDITOR_OVERLAY_CSS}</style>`;
        const slashBar = `<div class="o_studio_slash_hint" contenteditable="true">Type "/" for commands</div>`;
        if (raw.includes("</body>")) {
            return raw
                .replace("</head>", `${editorOverlayCss}</head>`)
                .replace("</body>", `${slashBar}</body>`);
        }
        return `<!DOCTYPE html><html><head>${editorOverlayCss}</head><body>${raw}${slashBar}</body></html>`;
    }

    setMode(mode) {
        this.state.mode = mode;
    }

    onNameInput(ev) {
        this.state.reportName = ev.target.value;
        this.state.dirty = true;
    }

    onPaperformatChange(ev) {
        this.state.paperformatId = ev.target.value;
        this.state.dirty = true;
    }

    setInPrintMenu(val) {
        this.state.inPrintMenu = val;
        this.state.dirty = true;
    }

    onAddGroup(ev) {
        const gid = Number(ev.target.value);
        if (gid && !this.state.selectedGroups.includes(gid)) {
            this.state.selectedGroups.push(gid);
            this.state.dirty = true;
        }
    }

    async onRecordChange(ev) {
        this.state.recordId = Number(ev.target.value);
        await this._refreshPreviewHtml();
    }

    async onPrevRecord() {
        const idx = this.state.records.findIndex((r) => r.id === this.state.recordId);
        if (idx > 0) {
            this.state.recordId = this.state.records[idx - 1].id;
            await this._refreshPreviewHtml();
        }
    }

    async onNextRecord() {
        const idx = this.state.records.findIndex((r) => r.id === this.state.recordId);
        if (idx >= 0 && idx < this.state.records.length - 1) {
            this.state.recordId = this.state.records[idx + 1].id;
            await this._refreshPreviewHtml();
        }
    }

    async _refreshPreviewHtml() {
        const res = await rpc("/web_studio/get_report_html", {
            report_id: this.props.reportId,
            record_id: this.state.recordId,
        });
        if (res && res.report_html) {
            this.state.reportHtml = res.report_html;
        }
    }

    selectSourceView(sv) {
        this.state.activeSourceId = sv.id;
        this.state.sourceArch = sv.arch || "";
    }

    onSourceArchInput(ev) {
        this.state.sourceArch = ev.target.value;
        this.state.dirty = true;
        this.state.undoStack = this.state.undoStack.slice(0, this.state.undoIndex + 1);
        this.state.undoStack.push(this.state.sourceArch);
        this.state.undoIndex = this.state.undoStack.length - 1;
    }

    onUndo() {
        if (this.state.undoIndex > 0) {
            this.state.undoIndex -= 1;
            this.state.sourceArch = this.state.undoStack[this.state.undoIndex];
            this.state.dirty = true;
        }
    }

    onRedo() {
        if (this.state.undoIndex < this.state.undoStack.length - 1) {
            this.state.undoIndex += 1;
            this.state.sourceArch = this.state.undoStack[this.state.undoIndex];
            this.state.dirty = true;
        }
    }

    onInsertDynamicField() {
        if (!this.state.sourceArch) {
            return;
        }
        const isShared = this.isSharedLayoutContext;
        this.dialog.add(DynamicFieldPickerDialog, {
            resModel: isShared ? "res.company" : this.props.resModel,
            mode: "field",
            onConfirm: ({ field, fieldLabel, subField, subLabel }) => {
                const chain = reportFieldPath(isShared, field, subField);
                const caption = subField ? `${fieldLabel} > ${subLabel}` : fieldLabel;
                const snippet = `<p><strong>${caption}: </strong><span t-field="${chain}"/></p>`;
                this.state.sourceArch = this.state.sourceArch.replace("</div>", `${snippet}</div>`);
                this.state.dirty = true;
                this.notification.add(_t("Inserted Dynamic Field (%s) into report template.", chain), {
                    type: "info",
                });
            },
        });
    }

    onInsertDynamicTable() {
        if (!this.state.sourceArch) {
            return;
        }
        const isShared = this.isSharedLayoutContext;
        const prefix = isShared ? "company" : "doc";
        this.dialog.add(DynamicFieldPickerDialog, {
            resModel: isShared ? "res.company" : this.props.resModel,
            mode: "table",
            onConfirm: ({ field, subField, subLabel }) => {
                const col = subField || "display_name";
                const snippet =
                    `<table class="table table-sm mt-2"><thead><tr><th>${subLabel}</th></tr></thead>` +
                    `<tbody><tr t-foreach="${prefix}.${field}" t-as="line">` +
                    `<td><span t-field="line.${col}"/></td></tr></tbody></table>`;
                this.state.sourceArch = this.state.sourceArch.replace("</div>", `${snippet}</div>`);
                this.state.dirty = true;
                this.notification.add(_t("Inserted Dynamic Table (%s) into report template.", field), {
                    type: "info",
                });
            },
        });
    }

    onFormatSource() {
        try {
            const doc = new DOMParser().parseFromString(this.state.sourceArch, "application/xml");
            if (!doc.querySelector("parsererror")) {
                this.state.sourceArch = new XMLSerializer()
                    .serializeToString(doc.documentElement)
                    .replace(/></g, ">\n<");
            }
        } catch {
            // keep source unchanged
        }
    }

    async onSave() {
        const xmlMap = {};
        if (this.state.activeSourceId && this.state.dirty) {
            xmlMap[this.state.activeSourceId] = this.state.sourceArch;
        }
        try {
            const res = await rpc("/web_studio/save_report", {
                report_id: this.props.reportId,
                record_id: this.state.recordId,
                report_changes: {
                    name: this.state.reportName,
                    paperformat_id: this.state.paperformatId
                        ? Number(this.state.paperformatId)
                        : false,
                    binding_model_id: this.state.inPrintMenu,
                    group_ids: this.state.selectedGroups,
                },
                xml_verbatim: xmlMap,
            });
            this.state.dirty = false;
            if (res && res.report_html) {
                this.state.reportHtml = res.report_html;
            }
            this.notification.add(_t("Report saved."), { type: "success" });
        } catch (err) {
            this.notification.add(
                (err && err.data && err.data.message) || err.message || "Could not save report.",
                { type: "danger" }
            );
        }
    }

    onDiscard() {
        if (!this.state.dirty) {
            if (this.props.onBackToReports) {
                this.props.onBackToReports();
            }
            return;
        }
        this.dialog.add(ConfirmationDialog, {
            title: _t("Discard Report Changes"),
            body: _t("Discard all unsaved edits on this report template?"),
            confirmLabel: _t("Discard"),
            confirm: async () => {
                this.state.dirty = false;
                await this._loadAll();
            },
            cancel: () => {},
        });
    }

    async onPrint() {
        if (!this.state.recordId) {
            return;
        }
        const act = await rpc("/web_studio/print_report", {
            report_id: this.props.reportId,
            record_id: this.state.recordId,
        });
        if (act) {
            await this.action.doAction(act);
        }
    }

    onResetReport() {
        this.dialog.add(ConfirmationDialog, {
            title: _t("Reset Report Customizations"),
            body: _t("Reset Studio QWeb customizations on this report to its standard layout?"),
            confirmLabel: _t("Reset"),
            confirm: async () => {
                await rpc("/web_studio/reset_report_archs", { report_id: this.props.reportId });
                this.state.dirty = false;
                await this._loadAll();
                this.notification.add(_t("Report reset to default."), { type: "success" });
            },
            cancel: () => {},
        });
    }

    async onTranslateReport() {
        if (!this.state.activeSourceId) {
            return;
        }
        const info = await rpc("/web_studio/get_view_translations", {
            view_id: this.state.activeSourceId,
        });
        this.state.languages = (info && info.languages) || [];
        this.state.translationTerms = (info && info.terms) || [];
        const count = this.state.translationTerms.length;
        this.notification.add(_t("Loaded %s translatable template term(s).", count), {
            type: "info",
        });
    }

    /**
     * Select a translation language by its bilingual label (R27): the language button is
     * matched and checked by the language name shown by the Community language data.
     */
    onSelectLanguage(label) {
        const found = findLanguageLabel(this.state.languages, label);
        this.state.activeLanguage = found ? found.code : "";
    }

    get languageButtons() {
        return this.state.languages.map((lang) => ({
            code: lang.code,
            label: getLanguageLabel(lang),
            active: this.state.activeLanguage === lang.code,
        }));
    }

    onStartResize(ev) {
        ev.preventDefault();
        const startX = ev.clientX;
        const startW = this.state.sidebarWidth;
        const onMove = (moveEv) => {
            const next = Math.max(200, Math.min(520, startW + (moveEv.clientX - startX)));
            this.state.sidebarWidth = next;
        };
        const onUp = () => {
            window.removeEventListener("mousemove", onMove);
            window.removeEventListener("mouseup", onUp);
        };
        window.addEventListener("mousemove", onMove);
        window.addEventListener("mouseup", onUp);
    }
}
