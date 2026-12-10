// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { SignTemplateEditor } from "@sign/template_editor/template_editor";
import { patch } from "@web/core/utils/patch";

patch(SignTemplateEditor.prototype, {
    async onExportAnswers() {
        const clientAction = await this.orm.call(
            "sign.template",
            "action_sign_template_open_linked_spreadsheet",
            [[this.templateId]]
        );
        if (clientAction) {
            await this.action.doAction(clientAction);
        }
    },
});
