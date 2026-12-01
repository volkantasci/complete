// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { EmbeddedFileComponent } from "@html_editor/others/embedded_components/backend/file/file";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";

patch(EmbeddedFileComponent.prototype, {
    setup() {
        super.setup(...arguments);
        this.knowledgeMacros = useService("knowledge_macros");
    },

    get knowledgeMacroTarget() {
        return this.knowledgeMacros?.getTarget() || null;
    },

    async onKnowledgeAttachFile() {
        await this.knowledgeMacros.runFileMacro("attachFile", this.fileModel);
    },

    async onKnowledgeSendFile() {
        await this.knowledgeMacros.runFileMacro("sendFile", this.fileModel);
    },
});
