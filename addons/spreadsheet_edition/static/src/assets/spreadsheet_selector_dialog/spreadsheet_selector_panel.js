// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { Pager } from "@web/core/pager/pager";
import { useService } from "@web/core/utils/hooks";

export class WorkbookGridSelectorPanel extends Component {
    static template = "spreadsheet_edition.WorkbookGridSelectorPanel";
    static components = { Pager };

    props = useProps({
        model: t.string(),
        displayName: t.string(),
        allowCreate: t.boolean().optional(true),
        selectedId: t.any().optional(),
        onSelectRecord: t.function(),
        onConfirmSelection: t.function(),
    });

    setup() {
        this.orm = useService("orm");
        this.state = proxy({
            records: [],
            total: 0,
            offset: 0,
            searchText: "",
            loading: false,
        });
        this._searchTimer = null;

        onWillStart(async () => {
            await this.fetchRecords();
            if (this.props.allowCreate) {
                this.props.onSelectRecord(false, this.props.model);
            } else if (this.state.records.length) {
                this.props.onSelectRecord(this.state.records[0].id, this.props.model);
            }
        });
    }

    get pageLimit() {
        return this.props.allowCreate && this.state.offset === 0 ? 9 : 10;
    }

    get blankCardLabel() {
        if (this.props.model === "spreadsheet.dashboard") {
            return _t("Blank dashboard");
        }
        return _t("Blank spreadsheet");
    }

    get pagerProps() {
        return {
            offset: this.state.offset,
            limit: this.pageLimit,
            total: this.state.total,
            onUpdate: async ({ offset }) => {
                this.state.offset = offset;
                await this.fetchRecords();
            },
        };
    }

    async fetchRecords() {
        this.state.loading = true;
        try {
            const domain = this.state.searchText.trim()
                ? [["name", "ilike", this.state.searchText.trim()]]
                : [];
            const res = await this.orm.call(this.props.model, "get_spreadsheets", [], {
                domain,
                offset: this.state.offset,
                limit: this.pageLimit,
            });
            this.state.total = (res && res.total) || 0;
            this.state.records = (res && res.records) || [];
        } finally {
            this.state.loading = false;
        }
    }

    onSearchInput(ev) {
        this.state.searchText = ev.target.value;
        this.state.offset = 0;
        if (this._searchTimer) {
            clearTimeout(this._searchTimer);
        }
        this._searchTimer = setTimeout(() => this.fetchRecords(), 250);
    }

    selectCard(recId) {
        this.props.onSelectRecord(recId, this.props.model);
    }

    doubleClickCard(recId) {
        this.props.onSelectRecord(recId, this.props.model);
        this.props.onConfirmSelection();
    }

    getThumbnailSrc(rec) {
        if (!rec.display_thumbnail) {
            return null;
        }
        if (String(rec.display_thumbnail).startsWith("data:")) {
            return rec.display_thumbnail;
        }
        return `data:image/jpeg;base64,${rec.display_thumbnail}`;
    }
}

export const SpreadsheetSelectorPanel = WorkbookGridSelectorPanel;
