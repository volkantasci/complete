// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { BuilderAction as BaseBuilderAction } from "@html_builder/core/builder_action";
import { Plugin as BaseEditorPlugin } from "@html_editor/plugin";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { SelectCreateDialog } from "@web/views/view_dialogs/select_create_dialog";
import { getModelName } from "@website/builder/plugins/form/utils";

const WEB_FORM_DEP = "websiteFormOption";
const STUDIO_OPT_ID = "studioFormOption";
const MORE_ACTION_ID = "studioMoreModels";
const ACCESS_ACTION_ID = "studioToggleFormAccess";
const SHARED_DEPS = [WEB_FORM_DEP, STUDIO_OPT_ID];
const MODEL_FIELDS = [
    "id",
    "name",
    "model",
    "website_form_label",
    "website_form_access",
    "website_form_key",
];
const PICKER_LIST_XMLID = "website_studio.select_simple_ir_model";

function normalizeStudioFormEntry(meta) {
    const label = meta.website_form_label || _t("Create %s", meta.name || meta.model);
    const key = meta.website_form_key || `website_studio.${meta.model}`;
    return {
        ...meta,
        website_form_label: label,
        website_form_key: key,
    };
}

function openConcreteModelPicker(dialogService, allowedIds) {
    return new Promise((resolve) => {
        dialogService.add(
            SelectCreateDialog,
            {
                title: _t("Choose Target Model"),
                resModel: "ir.model",
                multiSelect: false,
                noCreate: true,
                domain: [
                    ["transient", "=", false],
                    ["id", "in", allowedIds],
                ],
                context: { list_view_ref: PICKER_LIST_XMLID },
                onSelected: (selected) => resolve(selected[0] || false),
            },
            { onClose: () => resolve(false) }
        );
    });
}

function findCachedFormModel(deps, targetEl) {
    const techName = getModelName(targetEl);
    const items = deps[WEB_FORM_DEP].getModelsCache(targetEl) || [];
    return items.find((entry) => entry.model === techName) || null;
}

export class StudioMoreModelsAction extends BaseBuilderAction {
    static id = MORE_ACTION_ID;
    static dependencies = SHARED_DEPS;

    async load() {
        const concreteIds = (await rpc("/website_studio/get_selectable_model_ids", {})) || [];
        const chosenId = await openConcreteModelPicker(this.services.dialog, concreteIds);
        if (!chosenId) {
            return null;
        }
        const rows = await this.services.orm.read("ir.model", [chosenId], MODEL_FIELDS);
        if (!rows.length) {
            return null;
        }
        const prepared = { ...normalizeStudioFormEntry(rows[0]), website_form_access: true };
        return { modelRecord: prepared };
    }

    async apply({ editingElement: targetForm, loadResult }) {
        const picked = loadResult?.modelRecord;
        if (!picked) {
            return;
        }
        const studioOpt = this.dependencies[STUDIO_OPT_ID];
        const formOpt = this.dependencies[WEB_FORM_DEP];
        studioOpt.stageModelUpdate(picked);
        const list = formOpt.getModelsCache(targetForm) || [];
        const match = list.find((item) => item.id === picked.id);
        if (match) {
            Object.assign(match, picked);
        } else {
            list.push(picked);
        }
        const schema = await formOpt.prepareFormModel(targetForm, picked);
        await formOpt.applyFormModel(targetForm, picked, picked.id, schema);
    }
}

export class StudioToggleFormAccessAction extends BaseBuilderAction {
    static id = ACCESS_ACTION_ID;
    static dependencies = SHARED_DEPS;

    isApplied({ editingElement: targetForm }) {
        const techName = getModelName(targetForm);
        const staged = this.dependencies[STUDIO_OPT_ID].getPendingUpdate(techName);
        if (staged && Object.hasOwn(staged, "website_form_access")) {
            return Boolean(staged.website_form_access);
        }
        const current = findCachedFormModel(this.dependencies, targetForm);
        return Boolean(current?.website_form_access);
    }

    apply({ editingElement: targetForm }) {
        const current = findCachedFormModel(this.dependencies, targetForm);
        if (!current) {
            return;
        }
        const enabled = !this.isApplied({ editingElement: targetForm });
        current.website_form_access = enabled;
        const normalized = normalizeStudioFormEntry(current);
        this.dependencies[STUDIO_OPT_ID].stageModelUpdate({
            id: current.id,
            model: current.model,
            website_form_access: enabled,
            website_form_label: normalized.website_form_label,
            website_form_key: normalized.website_form_key,
        });
    }
}

export class StudioFormOptionPlugin extends BaseEditorPlugin {
    static id = STUDIO_OPT_ID;
    static dependencies = [WEB_FORM_DEP];
    static shared = ["stageModelUpdate", "getPendingUpdate"];

    setup() {
        this.queuedWrites = new Map();
    }

    stageModelUpdate(meta) {
        if (meta?.model && meta?.id) {
            this.queuedWrites.set(meta.model, { ...meta });
        }
    }

    getPendingUpdate(techName) {
        return this.queuedWrites.get(techName) || null;
    }

    async persistPendingModels() {
        for (const item of this.queuedWrites.values()) {
            const normalized = normalizeStudioFormEntry(item);
            const payload = {
                website_form_access: Boolean(item.website_form_access),
                website_form_key: normalized.website_form_key,
                website_form_label: normalized.website_form_label,
            };
            await this.services.orm.write("ir.model", [item.id], payload);
        }
        this.queuedWrites.clear();
    }

    resources = {
        builder_actions: {
            StudioMoreModelsAction,
            StudioToggleFormAccessAction,
        },
        on_will_save_handlers: this.persistPendingModels.bind(this),
    };
}

const websitePluginReg = registry.category("website-plugins");
websitePluginReg.add(STUDIO_OPT_ID, StudioFormOptionPlugin);
