// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { BuilderAction } from "@html_builder/core/builder_action";
import { Plugin } from "@html_editor/plugin";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { SelectCreateDialog } from "@web/views/view_dialogs/select_create_dialog";
import { getModelName } from "@website/builder/plugins/form/utils";

export class StudioMoreModelsAction extends BuilderAction {
    static id = "studioMoreModels";
    static dependencies = ["websiteFormOption", "studioFormOption"];

    async load() {
        const concreteIds = await rpc("/website_studio/get_selectable_model_ids", {});
        const pickedId = await new Promise((resolve) => {
            this.services.dialog.add(
                SelectCreateDialog,
                {
                    title: _t("Choose Target Model"),
                    resModel: "ir.model",
                    multiSelect: false,
                    noCreate: true,
                    domain: [
                        ["transient", "=", false],
                        ["id", "in", concreteIds || []],
                    ],
                    context: {
                        list_view_ref: "website_studio.select_simple_ir_model",
                    },
                    onSelected: (ids) => resolve(ids[0] || false),
                },
                { onClose: () => resolve(false) }
            );
        });
        if (!pickedId) {
            return null;
        }
        const [record] = await this.services.orm.read("ir.model", [pickedId], [
            "id",
            "name",
            "model",
            "website_form_label",
            "website_form_access",
            "website_form_key",
        ]);
        if (!record) {
            return null;
        }
        if (!record.website_form_label) {
            record.website_form_label = _t("Create %s", record.name);
        }
        if (!record.website_form_key) {
            record.website_form_key = `website_studio.${record.model}`;
        }
        record.website_form_access = true;
        return { modelRecord: record };
    }

    async apply({ editingElement: formEl, loadResult }) {
        const record = loadResult?.modelRecord;
        if (!record) {
            return;
        }
        this.dependencies.studioFormOption.stageModelUpdate(record);
        const cached = this.dependencies.websiteFormOption.getModelsCache(formEl) || [];
        const existing = cached.find((m) => m.id === record.id);
        if (existing) {
            Object.assign(existing, record);
        } else {
            cached.push(record);
        }
        const formInfo = await this.dependencies.websiteFormOption.prepareFormModel(formEl, record);
        await this.dependencies.websiteFormOption.applyFormModel(
            formEl,
            record,
            record.id,
            formInfo
        );
    }
}

export class StudioToggleFormAccessAction extends BuilderAction {
    static id = "studioToggleFormAccess";
    static dependencies = ["websiteFormOption", "studioFormOption"];

    isApplied({ editingElement: formEl }) {
        const modelName = getModelName(formEl);
        const pending = this.dependencies.studioFormOption.getPendingUpdate(modelName);
        if (pending && "website_form_access" in pending) {
            return Boolean(pending.website_form_access);
        }
        const cached = this.dependencies.websiteFormOption.getModelsCache(formEl) || [];
        const active = cached.find((m) => m.model === modelName);
        return Boolean(active?.website_form_access);
    }

    apply({ editingElement: formEl }) {
        const modelName = getModelName(formEl);
        const cached = this.dependencies.websiteFormOption.getModelsCache(formEl) || [];
        const active = cached.find((m) => m.model === modelName);
        if (!active) {
            return;
        }
        const nextVal = !this.isApplied({ editingElement: formEl });
        active.website_form_access = nextVal;
        this.dependencies.studioFormOption.stageModelUpdate({
            id: active.id,
            model: active.model,
            website_form_access: nextVal,
            website_form_label: active.website_form_label || _t("Create %s", active.name || active.model),
            website_form_key: active.website_form_key || `website_studio.${active.model}`,
        });
    }
}

export class StudioFormOptionPlugin extends Plugin {
    static id = "studioFormOption";
    static dependencies = ["websiteFormOption"];
    static shared = ["stageModelUpdate", "getPendingUpdate"];

    setup() {
        this.pendingModels = new Map();
    }

    stageModelUpdate(record) {
        if (record?.model && record?.id) {
            this.pendingModels.set(record.model, { ...record });
        }
    }

    getPendingUpdate(modelName) {
        return this.pendingModels.get(modelName) || null;
    }

    async persistPendingModels() {
        for (const [, entry] of this.pendingModels.entries()) {
            const vals = {
                website_form_access: Boolean(entry.website_form_access),
                website_form_key: entry.website_form_key || `website_studio.${entry.model}`,
            };
            if (entry.website_form_label) {
                vals.website_form_label = entry.website_form_label;
            }
            await this.services.orm.write("ir.model", [entry.id], vals);
        }
        this.pendingModels.clear();
    }

    resources = {
        builder_actions: {
            StudioMoreModelsAction,
            StudioToggleFormAccessAction,
        },
        on_will_save_handlers: this.persistPendingModels.bind(this),
    };
}

registry.category("website-plugins").add(StudioFormOptionPlugin.id, StudioFormOptionPlugin);
