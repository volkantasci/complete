// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onMounted, onWillUnmount, t, useProps } from "@odoo/owl";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";

export class DocumentsPreviewViewer extends Component {
    static template = "documents.DocumentsPreviewViewer";
    static components = { Dropdown, DropdownItem };

    props = useProps({
        doc: t.object(),
        rightPanelOpen: t.boolean(),
        pinnedActions: t.array(),
        isInternalUser: t.boolean().optional(),
        hasPrev: t.boolean(),
        hasNext: t.boolean(),
        position: t.number().optional(),
        total: t.number().optional(),
        onClose: t.function(),
        onPrev: t.function(),
        onNext: t.function(),
        onDownload: t.function(),
        onShare: t.function(),
        onPinnedAction: t.function(),
        onQuickAction: t.function(),
    });

    setup() {
        this._onKeyDown = (ev) => {
            if (ev.key === "Escape") {
                this.props.onClose();
            } else if (ev.key === "ArrowLeft" && this.props.hasPrev) {
                this.props.onPrev();
            } else if (ev.key === "ArrowRight" && this.props.hasNext) {
                this.props.onNext();
            }
        };
        onMounted(() => window.addEventListener("keydown", this._onKeyDown));
        onWillUnmount(() => window.removeEventListener("keydown", this._onKeyDown));
    }

    get isPdf() {
        const doc = this.props.doc;
        return (
            Boolean(doc.has_embedded_pdf) ||
            (doc.mimetype || "").includes("pdf") ||
            (doc.file_extension || "").toLowerCase() === "pdf"
        );
    }

    get canSplitPdf() {
        return this.isPdf && !this.props.doc.has_embedded_pdf;
    }

    get primaryPinnedActions() {
        return (this.props.pinnedActions || []).slice(0, 1);
    }

    get overflowPinnedActions() {
        return (this.props.pinnedActions || []).slice(1);
    }

    get isImage() {
        return (this.props.doc.mimetype || "").startsWith("image/");
    }

    get pdfViewerUrl() {
        // Let the browser render the original PDF natively: PDF.js' viewer
        // lacks the bundled CMaps/standard fonts needed for Arabic and
        // non-embedded-font documents, which produced garbled previews.
        return this.contentUrl;
    }

    get contentUrl() {
        return `/documents/content/${this.props.doc.access_token}`;
    }

    get counterLabel() {
        const pos = this.props.position;
        const total = this.props.total;
        if (!pos || !total) {
            return "";
        }
        return `${pos} / ${total}`;
    }
}
