// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";

export class RecurrenceScopeDialog extends Component {
    static template = "planning.RecurrenceScopeDialog";
    static components = { Dialog };

    props = useProps({
        title: t.string(),
        body: t.string(),
        confirmLabel: t.string().optional(),
        confirmClass: t.string().optional(),
        onConfirm: t.function(),
        onCancel: t.function().optional(),
        close: t.function(),
    });

    setup() {
        this.state = proxy({ scope: "this" });
    }

    onConfirm() {
        const chosen = this.state.scope;
        this.props.close();
        this.props.onConfirm(chosen);
    }

    onCancel() {
        this.props.close();
        this.props.onCancel?.();
    }
}

export function askRecurrenceScope(dialogService, { title, body, confirmLabel, confirmClass }) {
    return new Promise((resolve) => {
        let settled = false;
        dialogService.add(
            RecurrenceScopeDialog,
            {
                title,
                body,
                confirmLabel,
                confirmClass,
                onConfirm: (scope) => {
                    settled = true;
                    resolve(scope);
                },
                onCancel: () => {
                    settled = true;
                    resolve(null);
                },
            },
            {
                onClose: () => {
                    if (!settled) {
                        resolve(null);
                    }
                },
            }
        );
    });
}
