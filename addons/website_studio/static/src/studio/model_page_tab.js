// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";

export const ModelPageTab = {
    id: "website",
    label: _t("Model Pages"),
    sequence: 65,
    async enrichModelMeta(_env, resModel) {
        if (!resModel) {
            return { transient: true, is_abstract: true, is_auto: false, is_concrete: false };
        }
        return await rpc("/website_studio/get_model_flags", { res_model: resModel });
    },
    isDisabled(meta) {
        if (!meta || !meta.model) {
            return _t("Select a stored model to configure website pages.");
        }
        if (meta.is_abstract) {
            return _t("Model pages are unavailable for abstract models.");
        }
        if (meta.transient) {
            return _t("Model pages are unavailable for temporary wizard models.");
        }
        if (meta.is_auto === false) {
            return _t("Model pages are unavailable for database SQL-view models.");
        }
        return false;
    },
    async action(_env, { resModel, orm }) {
        const rows = await orm.searchRead(
            "ir.model",
            [["model", "=", resModel]],
            ["id", "name"],
            { limit: 1 }
        );
        const modelRow = rows[0] || {};
        const formViews = await orm.searchRead(
            "ir.model.data",
            [
                ["module", "=", "website_studio"],
                ["name", "=", "website_controller_page_form_dialog_new"],
            ],
            ["res_id"],
            { limit: 1 }
        );
        const formViewId = formViews[0]?.res_id || false;
        return {
            type: "ir.actions.act_window",
            name: _t("Model Pages"),
            res_model: "website.controller.page",
            domain: [["model", "=", resModel]],
            views: [
                [false, "kanban"],
                [false, "list"],
                [formViewId, "form"],
            ],
            context: {
                "website_studio.create_page": true,
                default_model: resModel,
                default_model_id: modelRow.id || false,
                default_name: modelRow.name || "",
                default_use_menu: true,
                default_auto_single_page: true,
            },
        };
    },
};

const tabsRegistry = registry.category("web_studio.editor_tabs");
if (!tabsRegistry.contains(ModelPageTab.id)) {
    tabsRegistry.add(ModelPageTab.id, ModelPageTab, { sequence: ModelPageTab.sequence });
}
