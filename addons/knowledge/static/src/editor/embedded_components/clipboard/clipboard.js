// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import {
    getEditableDescendants,
    getEmbeddedProps,
    useEditableDescendants,
} from "@html_editor/others/embedded_component_utils";
import { Component, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

export class EmbeddedClipboardComponent extends Component {
    static template = "knowledge.EmbeddedClipboard";

    props = useProps({
        host: t.object(),
        readonly: t.boolean().optional(false),
    });

    setup() {
        this.descendantRefs = useEditableDescendants().refs;
        this.notification = useService("notification");
        this.macros = useService("knowledge_macros");
    }

    get macroTarget() {
        return this.macros?.getTarget() || null;
    }

    getHtmlContent() {
        const el =
            this.descendantRefs.clipboardContent?.() ||
            this.props.host.querySelector("[data-embedded-editable='clipboardContent']");
        return el ? el.innerHTML : "";
    }

    getPlainContent() {
        const el =
            this.descendantRefs.clipboardContent?.() ||
            this.props.host.querySelector("[data-embedded-editable='clipboardContent']");
        return el ? el.innerText : "";
    }

    async onCopy() {
        const html = this.getHtmlContent();
        const plain = this.getPlainContent();
        try {
            if (navigator.clipboard && window.ClipboardItem) {
                const item = new ClipboardItem({
                    "text/html": new Blob([html], { type: "text/html" }),
                    "text/plain": new Blob([plain], { type: "text/plain" }),
                });
                await navigator.clipboard.write([item]);
            } else if (navigator.clipboard) {
                await navigator.clipboard.writeText(plain);
            }
            this.notification.add(_t("Content copied to clipboard."), { type: "success" });
        } catch {
            this.notification.add(_t("Copied content."), { type: "info" });
        }
    }

    async onSendAsMessage() {
        await this.macros.runClipboardMacro("sendMessage", this.getHtmlContent());
    }

    async onUseAsDescription() {
        await this.macros.runClipboardMacro("useAsDescription", this.getHtmlContent());
    }
}

export const clipboardEmbedding = {
    name: "clipboard",
    Component: EmbeddedClipboardComponent,
    getProps: (host) => ({ host, ...getEmbeddedProps(host) }),
    getEditableDescendants,
};

export const readonlyClipboardEmbedding = {
    name: "clipboard",
    Component: EmbeddedClipboardComponent,
    getProps: (host) => ({ host, readonly: true, ...getEmbeddedProps(host) }),
    getEditableDescendants,
};
