// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Plugin } from "@html_editor/plugin";

export class KnowledgeTitlePlugin extends Plugin {
    static id = "knowledgeTitle";
    static dependencies = ["baseContainer", "selection", "history"];

    resources = {
        normalize_processors: this.ensureLeadingTitle.bind(this),
        delete_backward_overrides: this.handleDeleteBackward.bind(this),
        is_node_removable_predicates: this.isNodeRemovable.bind(this),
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
            const h1 = this.dependencies.baseContainer.createBaseContainer({
                nodeName: "H1",
            });
            root.appendChild(h1);
        }
    }

    getLeadingTitle() {
        const first = this.editable.firstElementChild;
        return first && first.tagName === "H1" ? first : null;
    }

    isNodeRemovable(node) {
        // The leading title line must never be removed from the article body.
        if (node === this.getLeadingTitle()) {
            return false;
        }
        return undefined;
    }

    handleDeleteBackward() {
        // Protect the first line: Backspace at the very start of the leading H1
        // must not delete or merge the title line.
        const title = this.getLeadingTitle();
        if (!title) {
            return false;
        }
        const selection = this.dependencies.selection.getEditableSelection();
        if (!selection) {
            return false;
        }
        const { anchorNode, anchorOffset, focusNode, focusOffset } = selection;
        if (!title.contains(anchorNode) && anchorNode !== title) {
            return false;
        }
        if (anchorNode === focusNode && anchorOffset === focusOffset) {
            const before = this.document.createRange();
            before.setStart(title, 0);
            before.setEnd(anchorNode, anchorOffset);
            return before.toString() === "";
        }
        return false;
    }

    _notifyTitleSync() {
        const first = this.editable.firstElementChild;
        if (first && first.tagName === "H1") {
            const text = (first.innerText || "").replaceAll("\u200B", "").trim();
            this.config.knowledgeOnHeadingTitleChange?.(text);
        }
    }
}
