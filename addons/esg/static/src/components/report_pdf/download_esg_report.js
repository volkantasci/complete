// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, proxy, t, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class DownloadEsgReport extends Component {
    static template = "esg.DownloadEsgReport";

    props = useProps({
        action: t.object().optional(),
        actionId: t.any().optional(),
        className: t.string().optional(),
        updateActionState: t.function().optional(),
    });

    setup() {
        this.actionService = useService("action");
        this.state = proxy({
            includeChildArticles: true,
            includePdf: true,
        });
    }

    get articleId() {
        const params = this.props.action?.params || {};
        const context = this.props.action?.context || {};
        return params.articleId || params.active_id || context.active_id;
    }

    download() {
        if (!this.articleId) {
            return;
        }
        const query = new URLSearchParams();
        if (!this.state.includeChildArticles) {
            query.set("include_child_articles", "0");
        }
        if (!this.state.includePdf) {
            query.set("include_pdf", "0");
        }
        const suffix = query.toString() ? "?" + query.toString() : "";
        window.open("/esg/article/" + this.articleId + "/esg_report" + suffix, "_blank");
    }

    close() {
        this.actionService.doAction({ type: "ir.actions.act_window_close" });
    }
}

registry.category("actions").add("download_esg_report", DownloadEsgReport);
