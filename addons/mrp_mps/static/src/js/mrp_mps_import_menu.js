// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component } from "@odoo/owl";  // mps-clean
import { DropdownItem } from "@web/core/dropdown/dropdown_item";  // mps-clean
import { registry } from "@web/core/registry";  // mps-clean
import { STATIC_ACTIONS_GROUP_NUMBER } from "@web/search/action_menus/action_menus";  // mps-clean

/** Import records entry shown inside the search bar Favorites menu. */
export class MrpMpsImportRecordsMenu extends Component {  // mps-clean
    static template = "mrp_mps.ImportRecordsMenu";  // mps-clean
    static components = { DropdownItem };  // mps-clean

    get config() {
        return this.env.config || {};  // mps-clean
    }

    openImport() {
        const searchModel = this.env.searchModel;  // mps-clean
        const resModel = searchModel?.resModel || "mrp.production.schedule";  // mps-clean
        this.env.services.action.doAction({  // mps-clean
            type: "ir.actions.client",  // mps-clean
            tag: "import",
            params: {
                active_model: resModel,
                context: searchModel?.globalContext || {},  // mps-clean
            },
        });
    }

    downloadTemplate() {
        this.env.services.action.doAction({  // mps-clean
            type: "ir.actions.act_url",  // mps-clean
            url: "/mrp_mps/static/xls/mps_import_template.xlsx",  // mps-clean
            target: "self",
        });
    }
}

export const mpsImportRecordsMenuItem = {  // mps-clean
    Component: MrpMpsImportRecordsMenu,  // mps-clean
    groupNumber: STATIC_ACTIONS_GROUP_NUMBER,  // mps-clean
    isDisplayed: (env) => Boolean(env.config && env.config.mpsImportRecords),  // mps-clean
};

registry
    .category("favoriteMenu")
    .add("mps-import-records-menu", mpsImportRecordsMenuItem, { sequence: 4 });  // mps-clean
