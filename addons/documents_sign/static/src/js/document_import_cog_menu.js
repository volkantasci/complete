// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component } from "@odoo/owl";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { STATIC_ACTIONS_GROUP_NUMBER } from "@web/search/action_menus/action_menus";

const SIGN_TARGET_MODELS = new Set(["sign.request", "sign.template"]);
const IMPORT_WIZARD_MODEL = "sign.import.documents";

export class DocumentsPdfImportMenu extends Component {
    static template = "documents_sign.DocumentsPdfImportMenu";
    static components = { DropdownItem };

    setup() {
        this.action = useService("action");
    }

    async triggerImportDialog() {
        const modalTitle = _t("Import from Documents");
        await this.action.doAction({
            type: "ir.actions.act_window",
            view_mode: "form",
            target: "new",
            name: modalTitle,
            res_model: IMPORT_WIZARD_MODEL,
            views: [[false, "form"]],
        });
    }
}

const pdfImportCogDescriptor = {
    Component: DocumentsPdfImportMenu,
    groupNumber: STATIC_ACTIONS_GROUP_NUMBER,
    isDisplayed: async (env) => {
        const uiState = useService("ui");
        const modelName = env.searchModel?.resModel;
        if (uiState.isSmall || env.config.viewType === "form" || !SIGN_TARGET_MODELS.has(modelName)) {
            return false;
        }
        const allowed = await user.hasGroup("documents.group_documents_user");
        return Boolean(allowed);
    },
};

registry
    .category("cogMenu")
    .add("document-import-cog-menu", pdfImportCogDescriptor, { sequence: 15 });
