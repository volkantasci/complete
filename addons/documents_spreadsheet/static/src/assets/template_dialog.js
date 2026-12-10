// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { Pager } from "@web/core/pager/pager";
import { useService } from "@web/core/utils/hooks";

const TEMPLATES_PER_PAGE = 9;

export class TemplateDialog extends Component {
    static template = "documents_spreadsheet.TemplateDialog";
    static components = { Dialog, Pager };

    props = useProps({
        folderId: t.any().optional(false),
        folderKey: t.any().optional("MY"),
        context: t.object().optional({}),
        close: t.function(),
    });

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.ui = useService("ui");
        this.state = proxy({
            templates: [],
            total: 0,
            offset: 0,
            query: "",
            selectedTemplateId: false,
            folders: [],
            chosenFolder: this.hasConcreteFolder ? String(this.props.folderId) : "MY",
            busy: false,
        });
        this._debounceHandle = null;

        onWillStart(async () => {
            const jobs = [this.reloadTemplates()];
            if (!this.hasConcreteFolder) {
                jobs.push(this.loadFolders());
            }
            await Promise.all(jobs);
        });
    }

    get hasConcreteFolder() {
        return typeof this.props.folderId === "number" && this.props.folderId > 0;
    }

    get dialogTitle() {
        return _t("Create a Spreadsheet or select a Template");
    }

    get pagerConfig() {
        return {
            offset: this.state.offset,
            limit: TEMPLATES_PER_PAGE,
            total: this.state.total,
            onUpdate: async ({ offset }) => {
                this.state.offset = offset;
                await this.reloadTemplates();
            },
        };
    }

    async loadFolders() {
        const rows = await this.orm.call(
            "documents.document",
            "get_spreadsheet_creation_folders",
            []
        );
        this.state.folders = rows || [];
        if (this.props.folderKey === "COMPANY") {
            this.state.chosenFolder = "COMPANY";
        } else {
            this.state.chosenFolder = "MY";
        }
    }

    async reloadTemplates() {
        const term = (this.state.query || "").trim();
        const domain = term ? [["name", "ilike", term]] : [];
        const payload = await this.orm.call("spreadsheet.template", "get_spreadsheets", [], {
            domain,
            offset: this.state.offset,
            limit: TEMPLATES_PER_PAGE,
        });
        this.state.templates = (payload && payload.records) || [];
        this.state.total = (payload && payload.total) || 0;
    }

    onQueryChange(ev) {
        this.state.query = ev.target.value;
        this.state.offset = 0;
        if (this._debounceHandle) {
            clearTimeout(this._debounceHandle);
        }
        this._debounceHandle = setTimeout(() => this.reloadTemplates(), 200);
    }

    onFolderSelect(ev) {
        this.state.chosenFolder = ev.target.value;
    }

    pickTemplate(templateId) {
        this.state.selectedTemplateId = templateId;
    }

    async activateTemplate(templateId) {
        this.state.selectedTemplateId = templateId;
        await this.confirmCreation();
    }

    onDialogKeyDown(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            this.confirmCreation();
        } else if (ev.key === "Escape") {
            ev.preventDefault();
            this.props.close();
        }
    }

    thumbnailUrl(tpl) {
        if (!tpl || !tpl.display_thumbnail) {
            return null;
        }
        const raw = String(tpl.display_thumbnail);
        return raw.startsWith("data:") ? raw : `data:image/jpeg;base64,${raw}`;
    }

    _destinationVals() {
        if (this.hasConcreteFolder) {
            return { folder_id: this.props.folderId };
        }
        if (this.state.chosenFolder === "COMPANY") {
            return { folder_id: false, owner_id: false };
        }
        if (this.state.chosenFolder === "MY" || !this.state.chosenFolder) {
            return { folder_id: false };
        }
        const parsed = Number(this.state.chosenFolder);
        return Number.isFinite(parsed) && parsed > 0 ? { folder_id: parsed } : { folder_id: false };
    }

    async confirmCreation() {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            const vals = this._destinationVals();
            let action;
            if (this.state.selectedTemplateId) {
                action = await this.orm.call(
                    "spreadsheet.template",
                    "action_create_spreadsheet",
                    [[this.state.selectedTemplateId]],
                    { vals }
                );
            } else {
                action = await this.orm.call(
                    "documents.document",
                    "action_open_new_spreadsheet",
                    [vals]
                );
            }
            this.props.close();
            if (action) {
                await this.actionService.doAction(action);
            }
        } finally {
            this.state.busy = false;
        }
    }
}
