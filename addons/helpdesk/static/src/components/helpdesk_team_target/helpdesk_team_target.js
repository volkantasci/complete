// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onPatched, signal, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

export class HelpdeskTeamTarget extends Component {
    static template = "helpdesk.HelpdeskTeamTarget";

    props = useProps({
        value: t.number(),
        percentage: t.boolean().optional(false),
        rating: t.boolean().optional(false),
        hotkey: t.string().optional(),
        disabled: t.boolean().optional(false),
        update: t.function(),
    });

    inputRef = signal.ref();
    isEditing = signal(false);
    draftValue = signal("");

    setup() {
        this.notification = useService("notification");
        this._needsFocus = false;
        onPatched(() => {
            if (this._needsFocus && this.isEditing() && this.inputRef()) {
                this._needsFocus = false;
                this.inputRef().focus();
                this.inputRef().select();
            }
        });
    }

    get formattedValue() {
        const val = this.props.value;
        if (this.props.percentage) {
            return `${Math.round(val * 100) / 100}%`;
        }
        if (this.props.rating) {
            return `${Number(val).toFixed(1)} / 5`;
        }
        return String(Math.round(val));
    }

    startEditing() {
        if (this.props.disabled || this.isEditing()) {
            return;
        }
        this._needsFocus = true;
        this.draftValue.set(String(this.props.value));
        this.isEditing.set(true);
    }

    onDraftInput(ev) {
        this.draftValue.set(ev.target.value);
    }

    cancelEditing() {
        this._needsFocus = false;
        this.isEditing.set(false);
    }

    onInputKeydown(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            this.commitTarget();
        } else if (ev.key === "Escape") {
            ev.preventDefault();
            this.cancelEditing();
        }
    }

    async commitTarget() {
        if (!this.isEditing()) {
            return;
        }
        const rawVal = this.inputRef() ? this.inputRef().value : this.draftValue();
        const raw = (rawVal || "").trim().replace(",", ".");
        const parsed = Number(raw);
        let errorMsg = null;

        if (!raw || Number.isNaN(parsed) || parsed <= 0) {
            errorMsg = _t("Please enter a strictly positive number.");
        } else if (this.props.percentage && parsed > 100) {
            errorMsg = _t("SLA success target must be between 1 and 100%.");
        } else if (this.props.rating && parsed > 5) {
            errorMsg = _t("Customer rating target must be between 0.1 and 5.");
        } else if (!this.props.percentage && !this.props.rating && !Number.isInteger(parsed)) {
            errorMsg = _t("Closed tickets target must be a whole number.");
        }

        this._needsFocus = false;
        this.isEditing.set(false);

        if (errorMsg) {
            this.notification.add(errorMsg, { type: "danger" });
            return;
        }

        const finalVal =
            this.props.percentage || this.props.rating
                ? Math.round(parsed * 100) / 100
                : Math.round(parsed);

        if (finalVal !== this.props.value) {
            await this.props.update(finalVal);
        }
    }
}
