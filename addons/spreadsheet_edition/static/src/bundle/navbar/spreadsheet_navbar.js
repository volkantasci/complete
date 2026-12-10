// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { proxy, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { NavBar } from "@web/webclient/navbar/navbar";

export class SpreadsheetNavbar extends NavBar {
    static template = "spreadsheet_edition.SpreadsheetNavbar";

    props = useProps({
        spreadsheetName: t.string().optional(""),
        isReadonly: t.boolean().optional(false),
        isSynced: t.boolean().optional(true),
        breadcrumbLabel: t.string().optional(""),
        onBreadcrumbClick: t.function().optional(),
        onRename: t.function().optional(),
        showSyncStatus: t.boolean().optional(true),
        showFavorite: t.boolean().optional(false),
        isFavorited: t.boolean().optional(false),
        onToggleFavorite: t.function().optional(),
    });

    setup() {
        super.setup();
        this.ui = useService("ui");
        this.titleState = proxy({
            draft: this.props.spreadsheetName || "",
            editing: false,
        });
    }

    get displayTitle() {
        return this.titleState.editing ? this.titleState.draft : this.props.spreadsheetName || "";
    }

    get inputSize() {
        const len = Math.max(8, (this.displayTitle || "").length + 2);
        return Math.min(len, 42);
    }

    get syncLabel() {
        return this.props.isSynced ? _t("Saved") : _t("Saving");
    }

    onBrandClick() {
        if (this.props.onBreadcrumbClick) {
            this.props.onBreadcrumbClick();
        } else {
            this.actionService.doAction("home");
        }
    }

    onTitleFocus(ev) {
        if (this.props.isReadonly) {
            return;
        }
        this.titleState.editing = true;
        this.titleState.draft = this.props.spreadsheetName || "";
        const lower = this.titleState.draft.toLowerCase();
        if (lower.startsWith("untitled")) {
            ev.target.select();
        }
    }

    onTitleInput(ev) {
        this.titleState.draft = ev.target.value;
    }

    onTitleKeyDown(ev) {
        if (ev.key === "Enter") {
            ev.target.blur();
        } else if (ev.key === "Escape") {
            this.titleState.editing = false;
            this.titleState.draft = this.props.spreadsheetName || "";
            ev.target.blur();
        }
    }

    async onTitleBlur() {
        if (!this.titleState.editing) {
            return;
        }
        const cleaned = (this.titleState.draft || "").trim();
        this.titleState.editing = false;
        if (cleaned && cleaned !== this.props.spreadsheetName && this.props.onRename) {
            await this.props.onRename(cleaned);
        }
    }
}
