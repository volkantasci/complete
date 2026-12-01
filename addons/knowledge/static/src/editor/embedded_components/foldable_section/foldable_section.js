// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import {
    getEditableDescendants,
    getEmbeddedProps,
    StateChangeManager,
    useEditableDescendants,
    useEmbeddedState,
} from "@html_editor/others/embedded_component_utils";
import { Component, proxy, t, useProps } from "@odoo/owl";

export class EmbeddedFoldableSectionComponent extends Component {
    static template = "knowledge.EmbeddedFoldableSection";

    props = useProps({
        host: t.object(),
        isOpen: t.boolean().optional(true),
        readonly: t.boolean().optional(false),
    });

    setup() {
        this.descendantRefs = useEditableDescendants().refs;
        if (!this.props.readonly && this.props.host && this.env.getStateChangeManager) {
            this.embeddedState = useEmbeddedState(this.props.host);
            if (typeof this.embeddedState.isOpen !== "boolean") {
                this.embeddedState.isOpen = this.props.isOpen !== false;
            }
        } else {
            this.embeddedState = proxy({ isOpen: this.props.isOpen !== false });
        }
    }

    get isOpen() {
        return this.embeddedState.isOpen !== false;
    }

    onToggle() {
        this.embeddedState.isOpen = !this.isOpen;
    }
}

export const foldableSectionEmbedding = {
    name: "foldableSection",
    Component: EmbeddedFoldableSectionComponent,
    getProps: (host) => ({ host, ...getEmbeddedProps(host) }),
    getEditableDescendants,
    getStateChangeManager: (config) => new StateChangeManager(config),
};

export const readonlyFoldableSectionEmbedding = {
    name: "foldableSection",
    Component: EmbeddedFoldableSectionComponent,
    getProps: (host) => ({ host, readonly: true, ...getEmbeddedProps(host) }),
    getEditableDescendants,
};
