// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component } from "@odoo/owl";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { registry } from "@web/core/registry";
import { STATIC_ACTIONS_GROUP_NUMBER } from "@web/search/action_menus/action_menus";

/**
 * "Import records" favorite-menu entry for the MPS workspace.
 *
 * The item is shown only when the client action configuration enables
 * ``mpsImportRecords``; clicking it opens the standard import screen for
 * production schedules.
 */
export class MrpMpsImportRecordsMenu extends Component {
    static template = "mrp_mps.ImportRecordsMenu";
    static components = { DropdownItem };

    get config() {
        return this.env.config || {};
    }

    openImport() {
        const searchModel = this.env.searchModel;
        const resModel = searchModel?.resModel || "mrp.production.schedule";
        this.env.services.action.doAction({
            type: "ir.actions.client",
            tag: "import",
            params: {
                active_model: resModel,
                context: searchModel?.globalContext || {},
            },
        });
    }

    downloadTemplate() {
        const searchModel = this.env.searchModel;
        const resModel = searchModel?.resModel || "mrp.production.schedule";
        this.env.services.action.doAction({
            type: "ir.actions.act_url",
            url: "/mrp_mps/static/xls/mps_import_template.xlsx",
            target: "self",
        });
    }
}

export const mpsImportRecordsMenuItem = {
    Component: MrpMpsImportRecordsMenu,
    groupNumber: STATIC_ACTIONS_GROUP_NUMBER,
    isDisplayed: (env) => Boolean(env.config && env.config.mpsImportRecords),
};

registry
    .category("favoriteMenu")
    .add("mps-import-records-menu", mpsImportRecordsMenuItem, { sequence: 4 });

