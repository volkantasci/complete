// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { patch } from "@web/core/utils/patch";
import { useService } from "@web/core/utils/hooks";
import { FormController } from "@web/views/form/form_controller";

const EXCLUDED_KNOWLEDGE_MODELS = new Set([
    "knowledge.article",
    "knowledge.article.member",
    "knowledge.article.favorite",
    "knowledge.article.stage",
    "knowledge.invite",
    "res.config.settings",
]);

patch(FormController.prototype, {
    setup() {
        super.setup(...arguments);
        this.knowledgeCommandService = useService("command");
        this.knowledgeMacros = useService("knowledge_macros");
    },

    get showKnowledgeButton() {
        return (
            !this.env.inDialog &&
            this.props.resModel &&
            !EXCLUDED_KNOWLEDGE_MODELS.has(this.props.resModel)
        );
    },

    async onOpenKnowledgeFromForm() {
        const root = this.model?.root;
        if (root && root.dirty) {
            const saved = await root.save();
            if (!saved) {
                return;
            }
        }
        if (root && root.resId) {
            this.knowledgeMacros.registerFormTarget({
                resModel: this.props.resModel,
                resId: root.resId,
                displayName: root.data?.display_name || root.data?.name || "",
                fields: root.fields || {},
                hasChatter: Boolean(root.fields?.message_ids),
            });
        }
        this.knowledgeCommandService.openMainPalette({ searchValue: "?" });
    },
});
