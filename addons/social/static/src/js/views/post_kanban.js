/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */

import { onMounted, onPatched } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { KanbanRenderer } from "@web/views/kanban/kanban_renderer";
import { kanbanView } from "@web/views/kanban/kanban_view";

import { MediaCarouselDialog } from "../dialogs/media_carousel_dialog";

export class PostKanbanRenderer extends KanbanRenderer {
    setup() {
        super.setup();
        this.dialog = useService("dialog");

        onMounted(() => this._hydratePostImages());
        onPatched(() => this._hydratePostImages());
    }

    _hydratePostImages() {
        const root = this.rootRef?.();
        if (!root) {
            return;
        }
        const slots = root.querySelectorAll(".o_social_post_kanban_images");
        for (const slot of slots) {
            const raw = slot.dataset.imageUrls || "[]";
            if (slot.dataset.renderedUrls === raw) {
                continue;
            }
            slot.dataset.renderedUrls = raw;
            let urls = [];
            try {
                urls = JSON.parse(raw);
            } catch {
                urls = [];
            }
            slot.replaceChildren();
            if (!urls.length) {
                continue;
            }
            const items = urls.map((url) => ({
                contentType: "image",
                contentUrl: url,
                thumbnailUrl: url,
            }));
            const strip = document.createElement("div");
            strip.className =
                urls.length === 1
                    ? "o_social_media_strip o_social_media_strip_single"
                    : "o_social_media_strip o_social_media_strip_double d-flex gap-1";

            urls.slice(0, 2).forEach((url, idx) => {
                const tile = document.createElement("div");
                tile.className = "o_social_media_strip_tile position-relative flex-fill";
                tile.setAttribute("role", "button");

                const img = document.createElement("img");
                img.src = url;
                img.alt = _t("Post image");
                img.className = "w-100 h-100 object-fit-cover d-block";
                tile.appendChild(img);

                if (idx === 1 && urls.length > 2) {
                    const badge = document.createElement("span");
                    badge.className = "o_social_media_more_overlay";
                    badge.textContent = `+${urls.length - 2}`;
                    tile.appendChild(badge);
                }

                // Capture-phase click handler prevents opening the Social Post form
                tile.addEventListener(
                    "click",
                    (ev) => {
                        ev.stopPropagation();
                        ev.preventDefault();
                        this.dialog.add(MediaCarouselDialog, {
                            title: _t("Post Images"),
                            items,
                            activeIndex: idx,
                        });
                    },
                    true
                );
                strip.appendChild(tile);
            });
            slot.appendChild(strip);
        }
    }
}

export const socialPostKanbanView = {
    ...kanbanView,
    Renderer: PostKanbanRenderer,
};

registry.category("views").add("social_post_kanban_view", socialPostKanbanView);
