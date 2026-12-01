// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, onMounted } from "@odoo/owl";
import { MainComponentsContainer } from "@web/core/main_components_container";
import { useOwnDebugContext } from "@web/core/debug/debug_context";
import { useService } from "@web/core/utils/hooks";
import { session } from "@web/session";
import { ActionContainer } from "@web/webclient/actions/action_container";

export class KnowledgePortalWebClient extends Component {
    static template = "knowledge.PortalWebClient";
    static components = { ActionContainer, MainComponentsContainer };

    setup() {
        this.actionService = useService("action");
        useOwnDebugContext({ categories: ["default"] });

        onMounted(async () => {
            this.env.bus.trigger("WEB_CLIENT_READY");
            const articleId = session.knowledge_initial_article_id || false;
            const formViewId = session.knowledge_form_view_id || false;
            const showResolved = Boolean(session.knowledge_show_resolved_threads);
            await this.actionService.doAction(
                {
                    type: "ir.actions.act_window",
                    name: "Knowledge",
                    res_model: "knowledge.article",
                    res_id: articleId || undefined,
                    views: [[formViewId, "form"]],
                    view_mode: "form",
                    target: "current",
                    context: showResolved ? { knowledge_show_resolved_threads: true } : {},
                },
                {
                    clearBreadcrumbs: true,
                    props: articleId ? { resId: articleId } : {},
                }
            );
        });
    }
}
