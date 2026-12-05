/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */

import { Component, proxy, t, useListener, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";

export class MediaCarouselDialog extends Component {
    static template = "social.MediaCarouselDialog";
    static components = { Dialog };

    props = useProps({
        close: t.function(),
        title: t.string().optional(),
        items: t.array(t.object()),
        activeIndex: t.number().optional(0),
    });

    setup() {
        const startIndex = Math.max(
            0,
            Math.min(this.props.activeIndex || 0, Math.max(0, this.props.items.length - 1))
        );
        this.state = proxy({
            activeIndex: startIndex,
        });

        useListener(window, "keydown", (ev) => {
            if (ev.key === "ArrowLeft") {
                this.onPrev();
            } else if (ev.key === "ArrowRight") {
                this.onNext();
            }
        });
    }

    get dialogTitle() {
        return this.props.title || _t("Post Medias");
    }

    get currentItem() {
        return this.props.items[this.state.activeIndex] || null;
    }

    get hasMultiple() {
        return this.props.items.length > 1;
    }

    onPrev() {
        if (!this.hasMultiple) {
            return;
        }
        this.state.activeIndex =
            (this.state.activeIndex - 1 + this.props.items.length) % this.props.items.length;
    }

    onNext() {
        if (!this.hasMultiple) {
            return;
        }
        this.state.activeIndex = (this.state.activeIndex + 1) % this.props.items.length;
    }

    onSelectSlide(index) {
        this.state.activeIndex = index;
    }
}
