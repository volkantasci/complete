// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";
import { formView } from "@web/views/form/form_view";
import { KnowledgeArticleFormController } from "./knowledge_article_form_controller";

export const knowledgeArticleFormView = {
    ...formView,
    Controller: KnowledgeArticleFormController,
};

registry.category("views").add("knowledge_article_view_form", knowledgeArticleFormView);
