// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { MenuDialog } from "@website/components/dialog/edit_menu";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";

const RESERVED_HELPDESK_PATH = /^\/helpdesk(?:\/[^/]+-\d+)?\/?$/i;

patch(MenuDialog.prototype, {
    setup() {
        super.setup(...arguments);
        this.whNotify = useService("notification");
    },

    onClickOk() {
        const candidate = (this.getUrl ? this.getUrl() : this.state.url || "").trim();
        if (!this.state.isMegaMenu && RESERVED_HELPDESK_PATH.test(candidate)) {
            this.state.invalidUrl = true;
            this.whNotify.add(
                _t(
                    "The URL path '%s' is managed automatically. Turn on Website Form in the Helpdesk Team settings instead.",
                    candidate
                ),
                { type: "danger" }
            );
            return;
        }
        return super.onClickOk(...arguments);
    },
});
