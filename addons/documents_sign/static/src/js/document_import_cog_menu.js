// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component } from "@odoo/owl";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { STATIC_ACTIONS_GROUP_NUMBER } from "@web/search/action_menus/action_menus";

const ELIGIBLE_SIGN_MODELS = new Set(["sign.request", "sign.template"]);

export class DocumentImportCogMenu extends Component {
    static template = "documents_sign.DocumentImportCogMenu";
    static components = { DropdownItem };

    setup() {
        this.actionService = useService("action");
    }

    async onSelectImport() {
        await this.actionService.doAction({
            type: "ir.actions.act_window",
            name: _t("Import from Documents"),
            res_model: "sign.import.documents",
            view_mode: "form",
            views: [[false, "form"]],
            target: "new",
        });
    }
}

const importCogEntry = {
    Component: DocumentImportCogMenu,
    groupNumber: STATIC_ACTIONS_GROUP_NUMBER,
    isDisplayed: async ({ config, searchModel }) => {
        const ui = useService("ui");
        if (ui.isSmall || config.viewType === "form") {
            return false;
        }
        if (!searchModel || !ELIGIBLE_SIGN_MODELS.has(searchModel.resModel)) {
            return false;
        }
        return await user.hasGroup("documents.group_documents_user");
    },
};

registry.category("cogMenu").add("document-import-cog-menu", importCogEntry, { sequence: 15 });
