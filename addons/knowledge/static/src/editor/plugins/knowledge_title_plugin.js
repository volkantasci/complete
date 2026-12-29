// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Plugin } from "@html_editor/plugin";

export class KnowledgeTitlePlugin extends Plugin {
    static id = "knowledgeTitle";
    static dependencies = ["baseContainer", "selection", "history"];

    resources = {
        normalize_processors: this.ensureLeadingTitle.bind(this),
    };

    setup() {
        this.addDomListener(this.editable, "input", () => {
            this._notifyTitleSync();
        });
        this.addDomListener(this.editable, "blur", () => {
            this._notifyTitleSync();
        });
    }

    ensureLeadingTitle(root) {
        if (!root || root !== this.editable) {
            return;
        }
        const first = root.firstElementChild;
        if (!first) {
            const h1 = this.document.createElement("h1");
            h1.innerHTML = "<br>";
            root.appendChild(h1);
        }
    }

    _notifyTitleSync() {
        const first = this.editable.firstElementChild;
        if (first && first.tagName === "H1") {
            const text = (first.innerText || "").replaceAll("\u200B", "").trim();
            this.config.knowledgeOnHeadingTitleChange?.(text);
        }
    }
}
