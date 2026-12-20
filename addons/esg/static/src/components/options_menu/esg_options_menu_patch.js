// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { patch } from "@web/core/utils/patch";
import { KnowledgeOptionsMenu } from "@knowledge/components/options_menu/options_menu";

patch(KnowledgeOptionsMenu.prototype, {
    downloadEsgReport() {
        const articleId = this.props.record.resId;
        this.env.services.action.doAction({
            type: "ir.actions.client",
            tag: "download_esg_report",
            params: { articleId },
        });
    },
});
