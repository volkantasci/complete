// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Plugin } from "@html_editor/plugin";
import { uuid } from "@web/core/utils/strings";

const HEADING_SELECTOR = "h1, h2, h3, h4, h5, h6";

export class KnowledgeHeadingLinkPlugin extends Plugin {
    static id = "knowledgeHeadingLink";
    static dependencies = ["selection"];

    resources = {
        normalize_processors: this.ensureHeadingIds.bind(this),
    };

    ensureHeadingIds(root) {
        if (!root || !root.querySelectorAll) {
            return;
        }
        for (const heading of root.querySelectorAll(HEADING_SELECTOR)) {
            if (heading.closest("[data-embedded]")) {
                continue;
            }
            if (!heading.getAttribute("data-heading-link-id")) {
                heading.setAttribute("data-heading-link-id", uuid());
            }
        }
    }
}
