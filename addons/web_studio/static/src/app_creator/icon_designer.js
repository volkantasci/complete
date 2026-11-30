// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, proxy, signal, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { rpc } from "@web/core/network/rpc";

import {
    STUDIO_BG_SWATCHES,
    STUDIO_GLYPH_CHOICES,
    STUDIO_ICON_SWATCHES,
} from "@web_studio/client_action/studio_icons";

function resizeImageToPng64(file) {
    return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onerror = reject;
        reader.onload = () => {
            const img = new Image();
            img.onerror = reject;
            img.onload = () => {
                const canvas = document.createElement("canvas");
                canvas.width = 64;
                canvas.height = 64;
                const ctx = canvas.getContext("2d");
                ctx.clearRect(0, 0, 64, 64);
                ctx.drawImage(img, 0, 0, 64, 64);
                resolve(canvas.toDataURL("image/png"));
            };
            img.src = reader.result;
        };
        reader.readAsDataURL(file);
    });
}

export class IconDesigner extends Component {
    static template = "web_studio.IconDesigner";

    props = useProps({
        iconGlyph: t.string(),
        iconColor: t.string(),
        backgroundColor: t.string(),
        uploadedDataUrl: t.any().optional(),
        readonly: t.boolean().optional(),
        onChange: t.function().optional(),
    });

    uploadRef = signal.ref();

    setup() {
        this.bgSwatches = STUDIO_BG_SWATCHES;
        this.fgSwatches = STUDIO_ICON_SWATCHES;
        this.state = proxy({
            openPicker: null,
            search: "",
        });
    }

    get filteredGlyphs() {
        const q = (this.state.search || "").trim().toLowerCase();
        if (!q) {
            return STUDIO_GLYPH_CHOICES;
        }
        return STUDIO_GLYPH_CHOICES.filter(
            (g) => g.label.toLowerCase().includes(q) || g.name.toLowerCase().includes(q)
        );
    }

    togglePicker(which) {
        this.state.openPicker = this.state.openPicker === which ? null : which;
    }

    onSearchInput(ev) {
        this.state.search = ev.target.value;
    }

    selectBg(color) {
        this.state.openPicker = null;
        if (this.props.onChange) {
            this.props.onChange({ backgroundColor: color, uploadedDataUrl: null });
        }
    }

    selectFg(color) {
        this.state.openPicker = null;
        if (this.props.onChange) {
            this.props.onChange({ iconColor: color, uploadedDataUrl: null });
        }
    }

    selectGlyph(glyph) {
        this.state.openPicker = null;
        if (this.props.onChange) {
            this.props.onChange({ iconGlyph: glyph, uploadedDataUrl: null });
        }
    }

    triggerUpload() {
        const el = this.uploadRef();
        if (el) {
            el.click();
        }
    }

    async onUploadFile(ev) {
        const file = ev.target.files && ev.target.files[0];
        if (!file) {
            return;
        }
        const pngDataUrl = await resizeImageToPng64(file);
        if (this.props.onChange) {
            this.props.onChange({ uploadedDataUrl: pngDataUrl });
        }
    }
}

export class EditAppIconDialog extends Component {
    static template = "web_studio.EditAppIconDialog";
    static components = { Dialog, IconDesigner };

    props = useProps({
        menuId: t.number(),
        appName: t.string(),
        initialIcon: t.any().optional(),
        onSaved: t.function().optional(),
        close: t.function(),
    });

    setup() {
        const init = this.props.initialIcon || {};
        this.state = proxy({
            iconGlyph: init.glyph || "home",
            iconColor: init.color || "#00CEB3",
            backgroundColor: init.background || "#FFFFFF",
            uploadedDataUrl: init.kind === "image" ? init.src : null,
        });
    }

    onIconChanged(patch) {
        Object.assign(this.state, patch);
    }

    async onConfirm() {
        let iconPayload;
        if (this.state.uploadedDataUrl && this.state.uploadedDataUrl.startsWith("data:")) {
            const b64 = this.state.uploadedDataUrl.split(",", 2)[1];
            iconPayload = { web_icon_data: b64 };
        } else {
            iconPayload = [
                this.state.iconGlyph,
                this.state.iconColor,
                this.state.backgroundColor,
            ];
        }
        await rpc("/web_studio/edit_menu_icon", {
            menu_id: this.props.menuId,
            icon: iconPayload,
        });
        if (this.props.onSaved) {
            await this.props.onSaved();
        }
        this.props.close();
    }
}
