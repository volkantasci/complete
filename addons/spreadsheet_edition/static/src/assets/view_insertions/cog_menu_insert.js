// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component } from "@odoo/owl";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { canInsertInSpreadsheet, openSpreadsheetSelector } from "./insert_helpers";

export class SpreadsheetCogMenu extends Component {
    static template = "spreadsheet_edition.SpreadsheetCogMenu";
    static components = { Dropdown, DropdownItem };

    setup() {
        this.dialogService = useService("dialog");
        this.actionService = useService("action");
        this.orm = useService("orm");
    }

    get isListView() {
        return this.env.config && this.env.config.viewType === "list";
    }

    onLinkMenuInSpreadsheet() {
        const cfg = this.env.config || {};
        const sm = this.env.searchModel;
        const displayName = cfg.getDisplayName ? cfg.getDisplayName() : _t("Odoo View");
        openSpreadsheetSelector({
            env: this.env,
            dialogService: this.dialogService,
            actionService: this.actionService,
            orm: this.orm,
            type: "LINK",
            name: displayName,
            buildInitParams: ({ name }) => {
                const ctx = { ...((sm && sm.context) || {}) };
                if (
                    sm &&
                    sm.resModel === "documents.document" &&
                    cfg.documentsActiveFolderKey !== undefined
                ) {
                    ctx.searchpanel_default_user_folder_id = cfg.documentsActiveFolderKey;
                }
                return {
                    name,
                    actionId: cfg.actionId || false,
                    resModel: (sm && sm.resModel) || "",
                    viewType: cfg.viewType || "list",
                    domain: (sm && sm.domain) || [],
                    context: ctx,
                };
            },
        });
    }

    onInsertListInSpreadsheet() {
        const cfg = this.env.config || {};
        const sm = this.env.searchModel;
        const displayName = cfg.getDisplayName ? cfg.getDisplayName() : _t("List");
        const modelName = (sm && sm.resModel) || "";
        const fields = (sm && sm.searchViewFields) || {};
        const defaultCols = Object.keys(fields)
            .filter((k) => ["display_name", "name", "create_date", "write_date"].includes(k))
            .slice(0, 4);
        openSpreadsheetSelector({
            env: this.env,
            dialogService: this.dialogService,
            actionService: this.actionService,
            orm: this.orm,
            type: "LIST",
            name: displayName,
            threshold: 20,
            buildInitParams: ({ name, threshold }) => ({
                name,
                model: modelName,
                domain: (sm && sm.domain) || [],
                context: (sm && sm.context) || {},
                columns: defaultCols.length
                    ? defaultCols.map((c) => ({ name: c, type: (fields[c] && fields[c].type) || "char" }))
                    : [{ name: "display_name", type: "char" }],
                orderBy: [],
                linesNumber: threshold,
            }),
        });
    }
}

registry.category("cogMenu").add(
    "spreadsheet-cog-menu",
    {
        Component: SpreadsheetCogMenu,
        groupNumber: 30,
        isDisplayed: (env) =>
            canInsertInSpreadsheet() &&
            !(env.services && env.services.ui && env.services.ui.isSmall) &&
            Boolean(env.config && env.config.actionId && env.config.viewType !== "form"),
    },
    { sequence: 10 }
);
