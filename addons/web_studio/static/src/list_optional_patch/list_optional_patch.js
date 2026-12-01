// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { ListRenderer } from "@web/views/list/list_renderer";

patch(ListRenderer.prototype, {
    setup() {
        super.setup(...arguments);
        this.studioSvc = useService("studio");
        this.uiSvc = useService("ui");
    },

    get displayOptionalFields() {
        return super.displayOptionalFields || this.canOpenStudioFromList;
    },

    get canOpenStudioFromList() {
        return Boolean(
            user.isSystem &&
                !(this.uiSvc && this.uiSvc.isSmall) &&
                !this.studioSvc.mode &&
                this.studioSvc.isCurrentActionEditable()
        );
    },

    async onOpenStudioAddCustomField() {
        await this.studioSvc.open("editor", null, { viewType: "list" });
    },
});
