// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component } from "@odoo/owl";

export class DynamicElementPlaceholder extends Component {
    static template = "knowledge.DynamicElementPlaceholder";
}

export function makeDynamicPlaceholderEmbedding(name) {
    return {
        name,
        Component: DynamicElementPlaceholder,
    };
}
