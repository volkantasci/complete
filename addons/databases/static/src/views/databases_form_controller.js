// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { patch } from "@web/core/utils/patch";
import { FormController } from "@web/views/form/form_controller";

const TEMPLATE_WIZARD_MODEL = "project.template.create.wizard";

function normalizeDatabaseUrl(value) {
    const trimmed = (value || "").trim();
    if (!trimmed) {
        return false;
    }
    return /^[a-z][a-z0-9+.-]*:\/\//i.test(trimmed) ? trimmed : `https://${trimmed}`;
}

patch(FormController.prototype, {
    async save(params) {
        const root = this.model && this.model.root;
        if (root && root.resModel === TEMPLATE_WIZARD_MODEL) {
            const url = root.data && root.data.database_url;
            const normalized = normalizeDatabaseUrl(url);
            if (normalized && normalized !== url) {
                await root.update({ database_url: normalized });
            }
        }
        return super.save(params);
    },
});
