// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { rpc } from "@web/core/network/rpc";

export class XmlEditorPanel extends Component {
    static template = "web_studio.XmlEditorPanel";

    props = useProps({
        mainViewId: t.number(),
        onSaved: t.function(),
        onClose: t.function(),
    });

    setup() {
        this.state = proxy({
            views: [],
            activeViewId: this.props.mainViewId,
            archText: "",
            bannerDismissed: false,
            errorMsg: "",
        });
        onWillStart(async () => {
            await this._loadResources();
        });
    }

    async _loadResources() {
        const res = await rpc("/web_studio/get_xml_editor_resources", {
            key: String(this.props.mainViewId),
        });
        this.state.views = (res && res.views) || [];
        const studioView =
            this.state.views.find((v) => v.priority >= 99) || this.state.views[0] || null;
        if (studioView) {
            this.state.activeViewId = studioView.id;
            this.state.archText = studioView.arch || "";
        }
    }

    onSelectView(ev) {
        const vid = Number(ev.target.value);
        this.state.activeViewId = vid;
        const found = this.state.views.find((v) => v.id === vid);
        this.state.archText = found ? found.arch || "" : "";
        this.state.errorMsg = "";
    }

    onArchInput(ev) {
        this.state.archText = ev.target.value;
    }

    dismissBanner() {
        this.state.bannerDismissed = true;
    }

    onFormat() {
        try {
            const parser = new DOMParser();
            const doc = parser.parseFromString(this.state.archText, "application/xml");
            if (doc.querySelector("parsererror")) {
                this.state.errorMsg = "XML syntax error: cannot format.";
                return;
            }
            const serialized = new XMLSerializer().serializeToString(doc.documentElement);
            this.state.archText = serialized.replace(/></g, ">\n<");
            this.state.errorMsg = "";
        } catch (err) {
            this.state.errorMsg = err.message || "Unable to format XML.";
        }
    }

    async onSave() {
        this.state.errorMsg = "";
        try {
            await rpc("/web_studio/edit_view_arch", {
                view_id: this.state.activeViewId,
                view_arch: this.state.archText,
            });
            await this.props.onSaved();
        } catch (err) {
            this.state.errorMsg =
                (err && err.data && err.data.message) || err.message || "Failed to save XML.";
        }
    }
}
