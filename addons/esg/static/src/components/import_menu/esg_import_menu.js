// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component } from "@odoo/owl";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { STATIC_ACTIONS_GROUP_NUMBER } from "@web/search/action_menus/action_menus";

export class EsgImportRecords extends Component {
    static template = "esg.ImportRecords";
    static components = { DropdownItem };

    setup() {
        this.action = useService("action");
    }

    importRecords() {
        const { context } = this.env.searchModel;
        this.action.doAction({
            type: "ir.actions.client",
            tag: "import",
            params: {
                active_model: "esg.other.emission",
                context: context || {},
            },
        });
    }
}

export const esgImportMenuItem = {
    Component: EsgImportRecords,
    groupNumber: STATIC_ACTIONS_GROUP_NUMBER,
    isDisplayed: ({ config }) => {
        return (
            config.resModel === "esg.carbon.emission.report" &&
            ["kanban", "list", "graph", "pivot"].includes(config.viewType)
        );
    },
};

registry.category("cogMenu").add("esg_import_menu", esgImportMenuItem, { sequence: 2 });
