// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";

const PAGE_MODEL = "website.controller.page";
const NEW_DIALOG_NAME = "website_controller_page_form_dialog_new";
const EDITOR_TABS_KEY = "web_studio.editor_tabs";

function buildCreationContext(techName, modelInfo) {
    return {
        "website_studio.create_page": true,
        default_model: techName,
        default_model_id: modelInfo.id || false,
        default_name: modelInfo.name || "",
        default_use_menu: true,
        default_auto_single_page: true,
    };
}

function getDisabledNotice(meta) {
    if (!meta?.model) {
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
}

export const ModelPageTab = {
    id: "website",
    label: _t("Model Pages"),
    sequence: 65,
    async enrichModelMeta(_env, techName) {
        if (!techName) {
            return { transient: true, is_abstract: true, is_auto: false, is_concrete: false };
        }
        return await rpc("/website_studio/get_model_flags", { res_model: techName });
    },
    isDisabled: getDisabledNotice,
    async action(_env, ctx) {
        const modelRows = await ctx.orm.searchRead(
            "ir.model",
            [["model", "=", ctx.resModel]],
            ["id", "name"],
            { limit: 1 }
        );
        const xmlRows = await ctx.orm.searchRead(
            "ir.model.data",
            [
                ["module", "=", "website_studio"],
                ["name", "=", NEW_DIALOG_NAME],
            ],
            ["res_id"],
            { limit: 1 }
        );
        const dialogViewId = xmlRows[0]?.res_id || false;
        return {
            type: "ir.actions.act_window",
            name: _t("Model Pages"),
            res_model: PAGE_MODEL,
            domain: [["model", "=", ctx.resModel]],
            views: [
                [false, "kanban"],
                [false, "list"],
                [dialogViewId, "form"],
            ],
            context: buildCreationContext(ctx.resModel, modelRows[0] || {}),
        };
    },
};

const tabCategory = registry.category(EDITOR_TABS_KEY);
if (!tabCategory.contains(ModelPageTab.id)) {
    tabCategory.add(ModelPageTab.id, ModelPageTab, { sequence: ModelPageTab.sequence });
}
