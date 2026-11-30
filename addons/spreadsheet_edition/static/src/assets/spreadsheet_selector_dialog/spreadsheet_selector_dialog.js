// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import {
    SpreadsheetSelectorPanel as DefaultWorkbookGridPanel,
} from "./spreadsheet_selector_panel";

export const selectorPagesRegistry = registry.category(
    "spreadsheet_selector_dialog_pages_component"
);

export class TargetWorkbookSelectorModal extends Component {
    static template = "spreadsheet_edition.WorkbookPickerModal";
    static components = { Dialog, DefaultWorkbookGridPanel };

    props = useProps({
        type: t.string(),
        name: t.string(),
        threshold: t.number().optional(),
        maxThreshold: t.number().optional(),
        actionOptions: t.object().optional(),
        onConfirm: t.function(),
        close: t.function(),
    });

    setup() {
        this.orm = useService("orm");
        this.state = proxy({
            pages: [],
            activePageIndex: 0,
            entityName: this.props.name || "",
            threshold: this.props.threshold || 20,
            selectedModel: "",
            selectedId: false,
            submitting: false,
        });

        onWillStart(async () => {
            const targetModels = await this.orm.call(
                "spreadsheet.mixin",
                "get_selector_spreadsheet_models",
                []
            );
            this.state.pages = targetModels || [];
            if (this.state.pages.length) {
                const initial = this.state.pages[0];
                this.state.selectedModel = initial.model;
                this.state.selectedId = initial.allow_create ? false : null;
            }
        });
    }

    get entityLabel() {
        const captions = {
            PIVOT: _t("Pivot name"),
            LIST: _t("List name"),
            CHART: _t("Graph name"),
            LINK: _t("Link name"),
        };
        return captions[this.props.type] || _t("Name");
    }

    get activePage() {
        return this.state.pages[this.state.activePageIndex] || null;
    }

    getPageComponent(page) {
        if (page && page.component && selectorPagesRegistry.contains(page.component)) {
            return selectorPagesRegistry.get(page.component);
        }
        return DefaultWorkbookGridPanel;
    }

    onEntityNameInput(ev) {
        this.state.entityName = ev.target.value;
    }

    onThresholdInput(ev) {
        const parsed = parseInt(ev.target.value, 10);
        this.state.threshold = Number.isFinite(parsed) && parsed > 0 ? parsed : 1;
    }

    onSelectTab(idx) {
        this.state.activePageIndex = idx;
        const page = this.state.pages[idx];
        if (page) {
            this.state.selectedModel = page.model;
            this.state.selectedId = page.allow_create ? false : null;
        }
    }

    onSelectRecord(recId, modelName) {
        this.state.selectedModel = modelName;
        this.state.selectedId = recId;
    }

    onKeyDown(ev) {
        if (ev.key === "Enter" && ev.target.tagName !== "TEXTAREA") {
            ev.preventDefault();
            this.onConfirm();
        }
    }

    async onConfirm() {
        if (this.state.submitting || !this.state.selectedModel) {
            return;
        }
        this.state.submitting = true;
        try {
            const page = this.activePage;
            await this.props.onConfirm({
                model: this.state.selectedModel,
                spreadsheetId: this.state.selectedId,
                name: (this.state.entityName || "").trim() || this.props.name,
                threshold: Math.max(1, parseInt(this.state.threshold, 10) || 20),
                page,
            });
            this.props.close();
        } finally {
            this.state.submitting = false;
        }
    }
}

export const SpreadsheetSelectorDialog = TargetWorkbookSelectorModal;
